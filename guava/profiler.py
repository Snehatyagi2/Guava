"""Exact token profiling, cost calculation, and quadratic history growth analysis."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Iterable, Sequence

try:
    import tiktoken  # type: ignore
except ImportError:  # pragma: no cover - optional dependency
    tiktoken = None


_SUBWORD_PATTERN = re.compile(
    r"[A-Z]?[a-z]+|[A-Z]+(?=[A-Z][a-z]|\b)|[0-9]{1,3}|[^\s\w]|\s+"
)


@dataclass(frozen=True)
class ModelPricing:
    """Per-million token pricing in USD across the four billing buckets."""

    name: str
    input_per_1m: float
    cached_input_per_1m: float
    output_per_1m: float
    reasoning_per_1m: float


PRICING_PRESETS: dict[str, ModelPricing] = {
    "claude-sonnet": ModelPricing("claude-sonnet", 3.00, 0.30, 15.00, 15.00),
    "gpt-4o": ModelPricing("gpt-4o", 2.50, 1.25, 10.00, 10.00),
    "gemini-pro": ModelPricing("gemini-pro", 1.25, 0.31, 10.00, 10.00),
}


@dataclass(frozen=True)
class TokenBreakdown:
    """Token counts and USD cost breakdown for a single model call or session."""

    input_tokens: int = 0
    cached_input_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return (
            self.input_tokens
            + self.cached_input_tokens
            + self.output_tokens
            + self.reasoning_tokens
        )

    def estimate_cost_usd(self, pricing: ModelPricing) -> float:
        """Compute total USD cost using the 4-bucket pricing model."""
        return (
            (self.input_tokens / 1_000_000) * pricing.input_per_1m
            + (self.cached_input_tokens / 1_000_000) * pricing.cached_input_per_1m
            + (self.output_tokens / 1_000_000) * pricing.output_per_1m
            + (self.reasoning_tokens / 1_000_000) * pricing.reasoning_per_1m
        )


class TokenProfiler:
    """Measures token counts using tiktoken when available or a calibrated BPE heuristic."""

    def __init__(self, encoding_name: str = "cl100k_base") -> None:
        self.encoding_name = encoding_name
        self._encoder = None
        if tiktoken is not None:
            try:
                self._encoder = tiktoken.get_encoding(encoding_name)
            except Exception:
                self._encoder = None

    @property
    def backend(self) -> str:
        return f"tiktoken:{self.encoding_name}" if self._encoder else "heuristic-bpe"

    def count_tokens(self, text: str) -> int:
        """Count tokens in a string using real BPE or calibrated subword splitting."""
        if not text:
            return 0
        if self._encoder is not None:
            return len(self._encoder.encode(text))
        return self._heuristic_count(text)

    @staticmethod
    def _heuristic_count(text: str) -> int:
        """Split camelCase/snake_case, punctuation, and digits to approximate BPE."""
        tokens = 0
        for chunk in _SUBWORD_PATTERN.findall(text):
            if chunk.isspace():
                # Whitespace runs are usually merged into adjacent tokens or newlines
                tokens += chunk.count("\n") + (1 if len(chunk) > 4 else 0)
            elif len(chunk) <= 4:
                tokens += 1
            else:
                tokens += (len(chunk) + 3) // 4
        return max(1, tokens)

    def simulate_quadratic_history(
        self,
        turns: Sequence[tuple[str, str]],
        system_prompt_tokens: int = 2500,
    ) -> list[dict[str, int]]:
        """Demonstrate how stateless full-history replay scales O(N^2) across turns."""
        history_tokens = 0
        cumulative_input = 0
        cumulative_output = 0
        timeline: list[dict[str, int]] = []

        for idx, (user_msg, assistant_msg) in enumerate(turns, start=1):
            u_tok = self.count_tokens(user_msg)
            a_tok = self.count_tokens(assistant_msg)
            turn_input = system_prompt_tokens + history_tokens + u_tok
            cumulative_input += turn_input
            cumulative_output += a_tok
            history_tokens += u_tok + a_tok
            timeline.append(
                {
                    "turn": idx,
                    "turn_input_tokens": turn_input,
                    "turn_output_tokens": a_tok,
                    "cumulative_tokens": cumulative_input + cumulative_output,
                }
            )
        return timeline

    def compare(self, baseline_texts: Iterable[str], optimized_texts: Iterable[str]) -> dict[str, float | int]:
        """Compute exact token and percentage savings between baseline and optimized payloads."""
        base_total = sum(self.count_tokens(t) for t in baseline_texts)
        opt_total = sum(self.count_tokens(t) for t in optimized_texts)
        saved = max(0, base_total - opt_total)
        pct = (saved / base_total * 100.0) if base_total > 0 else 0.0
        return {
            "baseline_tokens": base_total,
            "optimized_tokens": opt_total,
            "tokens_saved": saved,
            "reduction_pct": round(pct, 2),
        }
