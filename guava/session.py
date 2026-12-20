"""Stateful GuavaSession pipeline with token-budget tracking and <40% auto-Ultra shift."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from guava.ast_slicer import ASTSlicer
from guava.compressor import ContextCompressor, PromptPayload
from guava.config import GuavaConfig
from guava.memory import HybridMemoryManager
from guava.profiler import TokenProfiler
from guava.router import ComplexityRouter, RouteDecision


@dataclass(frozen=True)
class BudgetStatus:
    """Tracks utilized vs remaining token budget and <40% threshold warnings."""

    token_budget: int
    utilized_tokens: int
    remaining_tokens: int
    remaining_pct: float
    warning_triggered: bool
    active_mode: str
    warning_message: str = ""


@dataclass(frozen=True)
class PreparedTurn:
    """Result of preparing a user turn through Guava."""

    compression_active: bool
    payload: PromptPayload
    raw_tokens: int
    optimized_tokens: int
    tokens_saved: int
    route: RouteDecision | None = None
    budget: BudgetStatus | None = None


class GuavaSession:
    """End-to-end stateful session pipeline for AI coding agents."""

    def __init__(
        self,
        system_prompt: str = "You are a helpful AI coding assistant.",
        tool_summaries: str = "",
        db_path: str | Path = ":memory:",
        trigger_word: str = "guava",
        working_window_size: int = 2,
        config: GuavaConfig | None = None,
    ) -> None:
        self.config = config or GuavaConfig()
        self.system_prompt = system_prompt
        self.tool_summaries = tool_summaries
        self.profiler = TokenProfiler()
        self.slicer = ASTSlicer(profiler=self.profiler)
        self.memory = HybridMemoryManager(
            db_path=db_path,
            working_window_size=working_window_size,
            profiler=self.profiler,
        )
        self.compressor = ContextCompressor(
            trigger_word=trigger_word,
            active=False,
            intensity=self.config.voice_level,
        )
        self.utilized_tokens = 0

    def budget_status(self) -> BudgetStatus:
        """Calculate utilized/remaining tokens and auto-shift to Ultra when <40% remains."""
        budget = max(1, self.config.token_budget)
        remaining = max(0, budget - self.utilized_tokens)
        remaining_pct = round(remaining / budget * 100.0, 2)
        warning_triggered = remaining_pct < self.config.warn_below_pct
        warning_msg = ""

        if warning_triggered:
            self.compressor.active = True
            if self.compressor.intensity not in ("ultra", "super_ultra", "mega"):
                self.compressor.intensity = "ultra"
            warning_msg = (
                f"WARNING: Only {remaining_pct:.1f}% token budget left "
                f"({remaining:,}/{budget:,}). Auto-shifted to {self.compressor.intensity} mode "
                "(1-2 sentences, code/results only)."
            )

        return BudgetStatus(
            token_budget=budget,
            utilized_tokens=self.utilized_tokens,
            remaining_tokens=remaining,
            remaining_pct=remaining_pct,
            warning_triggered=warning_triggered,
            active_mode=self.compressor.intensity if self.compressor.active else "off",
            warning_message=warning_msg,
        )

    def prepare_turn(
        self,
        user_message: str,
        *,
        file_path: str | Path | None = None,
        target_symbols: list[str] | None = None,
        raw_log: str | None = None,
    ) -> PreparedTurn:
        """Process a user turn while keeping the user's prompt untouched and enforcing <40% budget shifts."""
        active, cleaned_query = self.compressor.handle_toggle(user_message)
        query_to_send = cleaned_query or user_message

        # Check budget before building turn; auto-shifts to ultra if <40% left
        pre_budget = self.budget_status()
        if pre_budget.warning_triggered:
            active = True

        read_less_on = active and self.config.read_less
        say_less_on = active and self.config.say_less

        code_block = ""
        raw_code_tokens = 0
        if file_path is not None:
            p = Path(file_path)
            src = p.read_text(encoding="utf-8")
            raw_code_tokens = self.profiler.count_tokens(src)
            if read_less_on and target_symbols:
                code_block = self.slicer.slice_symbols(src, target_symbols, file_path=str(p)).content
            elif read_less_on:
                code_block = self.slicer.elide_source(src, file_path=str(p))
            else:
                code_block = src

        log_block = ""
        raw_log_tokens = 0
        if raw_log:
            raw_log_tokens = self.profiler.count_tokens(raw_log)
            log_block = self.compressor.trim_logs(raw_log) if read_less_on else raw_log

        combined_slices = "\n\n".join(b for b in (code_block, log_block) if b)
        dynamic_memory = self.memory.build_context(query_to_send) if read_less_on else self._full_history_text()

        directive = self.compressor.output_directive() if say_less_on else ""
        if directive:
            dynamic_memory = f"{dynamic_memory}\n\n{directive}".strip()

        payload = self.compressor.build_cache_aligned_prompt(
            static_system_prompt=self.system_prompt,
            tool_summaries=self.tool_summaries,
            dynamic_memory=dynamic_memory,
            code_slices=combined_slices,
            user_query=query_to_send,
        )

        route = (
            ComplexityRouter.route(query_to_send, code_tokens=self.profiler.count_tokens(code_block))
            if self.config.auto
            else None
        )

        raw_total = (
            self.profiler.count_tokens(self.system_prompt)
            + self.profiler.count_tokens(self.tool_summaries)
            + self.profiler.count_tokens(self._full_history_text())
            + raw_code_tokens
            + raw_log_tokens
            + self.profiler.count_tokens(user_message)
        )
        opt_total = self.profiler.count_tokens(payload.render())
        saved = max(0, raw_total - opt_total)
        self.utilized_tokens += opt_total

        return PreparedTurn(
            compression_active=active,
            payload=payload,
            raw_tokens=raw_total,
            optimized_tokens=opt_total,
            tokens_saved=saved,
            route=route,
            budget=self.budget_status(),
        )

    def record_response(self, user_message: str, assistant_message: str) -> None:
        """Record a completed turn into 3-tier hybrid memory and count output tokens."""
        self.utilized_tokens += self.profiler.count_tokens(assistant_message)
        self.memory.add_turn(user_message, assistant_message)

    def _full_history_text(self) -> str:
        rows = self.memory._conn.execute("SELECT user_msg, assistant_msg FROM turns").fetchall()
        all_turns = [(u, a) for u, a in rows] + list(self.memory._working)
        return "\n".join(f"U: {u}\nA: {a}" for u, a in all_turns)

    def close(self) -> None:
        self.memory.close()
