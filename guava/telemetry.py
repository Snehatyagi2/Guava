"""OpenTelemetry-style GenAI token, cache, and latency telemetry collector."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json


@dataclass(frozen=True)
class GenAISpan:
    """Single request telemetry record following OpenTelemetry GenAI semantic conventions."""

    model: str
    prompt_tokens: int
    completion_tokens: int
    tokens_saved: int
    cache_status: str  # "exact", "semantic", or "miss"
    overhead_ms: float


@dataclass
class TelemetryTracker:
    """Aggregates token usage, cache hit rates, and p50/p95 gateway overhead."""

    spans: list[GenAISpan] = field(default_factory=list)

    def record(
        self,
        *,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        tokens_saved: int,
        cache_status: str = "miss",
        overhead_ms: float = 0.0,
    ) -> GenAISpan:
        span = GenAISpan(
            model=model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            tokens_saved=tokens_saved,
            cache_status=cache_status,
            overhead_ms=round(overhead_ms, 3),
        )
        self.spans.append(span)
        return span

    def summary(self) -> dict[str, float | int]:
        total = len(self.spans)
        if total == 0:
            return {
                "requests": 0,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "tokens_saved": 0,
                "cache_hit_rate": 0.0,
                "p50_overhead_ms": 0.0,
                "p95_overhead_ms": 0.0,
            }

        hits = sum(1 for s in self.spans if s.cache_status in ("exact", "semantic"))
        latencies = sorted(s.overhead_ms for s in self.spans)
        p50 = latencies[int((total - 1) * 0.50)]
        p95 = latencies[int((total - 1) * 0.95)]

        return {
            "requests": total,
            "prompt_tokens": sum(s.prompt_tokens for s in self.spans),
            "completion_tokens": sum(s.completion_tokens for s in self.spans),
            "tokens_saved": sum(s.tokens_saved for s in self.spans),
            "cache_hit_rate": round(hits / total * 100.0, 2),
            "p50_overhead_ms": p50,
            "p95_overhead_ms": p95,
        }

    def export_json(self) -> str:
        return json.dumps(
            {"summary": self.summary(), "spans": [asdict(s) for s in self.spans]},
            indent=2,
        )
