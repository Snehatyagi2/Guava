"""Stateful GuavaSession pipeline combining toggleable compression, AST slicing, memory, and profiling."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from guava.ast_slicer import ASTSlicer
from guava.compressor import ContextCompressor, PromptPayload
from guava.memory import HybridMemoryManager
from guava.profiler import TokenProfiler


@dataclass(frozen=True)
class PreparedTurn:
    """Result of preparing a user turn through Guava."""

    compression_active: bool
    payload: PromptPayload
    raw_tokens: int
    optimized_tokens: int
    tokens_saved: int


class GuavaSession:
    """End-to-end stateful session pipeline for live AI chat and coding workflows."""

    def __init__(
        self,
        system_prompt: str = "You are a helpful AI coding assistant.",
        tool_summaries: str = "",
        db_path: str | Path = ":memory:",
        trigger_word: str = "guava",
        working_window_size: int = 2,
    ) -> None:
        self.system_prompt = system_prompt
        self.tool_summaries = tool_summaries
        self.profiler = TokenProfiler()
        self.slicer = ASTSlicer(profiler=self.profiler)
        self.memory = HybridMemoryManager(
            db_path=db_path,
            working_window_size=working_window_size,
            profiler=self.profiler,
        )
        self.compressor = ContextCompressor(trigger_word=trigger_word, active=False)

    def prepare_turn(
        self,
        user_message: str,
        *,
        file_path: str | Path | None = None,
        target_symbols: list[str] | None = None,
        raw_log: str | None = None,
    ) -> PreparedTurn:
        """Process a user message, optional source file, and optional log into a cache-aligned payload."""
        active, cleaned_query = self.compressor.handle_toggle(user_message)
        query_to_send = self.compressor.minify_prompt(cleaned_query) if active else cleaned_query

        code_block = ""
        raw_code_tokens = 0
        if file_path is not None:
            p = Path(file_path)
            src = p.read_text(encoding="utf-8")
            raw_code_tokens = self.profiler.count_tokens(src)
            if active and target_symbols:
                code_block = self.slicer.slice_symbols(src, target_symbols, file_path=str(p)).content
            elif active:
                code_block = self.slicer.elide_source(src, file_path=str(p))
            else:
                code_block = src

        log_block = ""
        raw_log_tokens = 0
        if raw_log:
            raw_log_tokens = self.profiler.count_tokens(raw_log)
            log_block = self.compressor.trim_logs(raw_log) if active else raw_log

        combined_slices = "\n\n".join(b for b in (code_block, log_block) if b)
        dynamic_memory = self.memory.build_context(query_to_send) if active else self._full_history_text()
        directive = self.compressor.output_directive()
        if directive:
            dynamic_memory = f"{dynamic_memory}\n\n{directive}".strip()

        payload = self.compressor.build_cache_aligned_prompt(
            static_system_prompt=self.system_prompt,
            tool_summaries=self.tool_summaries,
            dynamic_memory=dynamic_memory,
            code_slices=combined_slices,
            user_query=query_to_send,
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

        return PreparedTurn(
            compression_active=active,
            payload=payload,
            raw_tokens=raw_total,
            optimized_tokens=opt_total,
            tokens_saved=saved,
        )

    def record_response(self, user_message: str, assistant_message: str) -> None:
        """Record a completed turn into 3-tier hybrid memory."""
        self.memory.add_turn(user_message, assistant_message)

    def _full_history_text(self) -> str:
        rows = self.memory._conn.execute("SELECT user_msg, assistant_msg FROM turns").fetchall()
        all_turns = [(u, a) for u, a in rows] + list(self.memory._working)
        return "\n".join(f"U: {u}\nA: {a}" for u, a in all_turns)

    def close(self) -> None:
        self.memory.close()
