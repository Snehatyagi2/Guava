"""Automated before-vs-after benchmark suite for Guava token reduction."""

from __future__ import annotations

from dataclasses import dataclass
from guava.ast_slicer import ASTSlicer
from guava.compressor import ContextCompressor
from guava.memory import HybridMemoryManager
from guava.profiler import PRICING_PRESETS, TokenBreakdown, TokenProfiler

_SAMPLE_MODULE = '''"""Sample billing and auth service module for benchmarking AST slicing."""

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import hmac
from typing import Optional


@dataclass
class UserSession:
    user_id: str
    email: str
    plan: str
    created_at: datetime


def _constant_time_compare(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def verify_webhook_signature(payload: str, signature: str, secret: str) -> bool:
    """Verify HMAC-SHA256 webhook signature."""
    digest = hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return _constant_time_compare(digest, signature)


def calculate_monthly_invoice(seats: int, price_per_seat: float, discount_pct: float = 0.0) -> float:
    """Compute monthly invoice total after discount."""
    if seats < 0 or price_per_seat < 0:
        raise ValueError("seats and price_per_seat must be non-negative")
    subtotal = seats * price_per_seat
    return round(subtotal * (1.0 - discount_pct / 100.0), 2)


def format_audit_log(session: UserSession, action: str, metadata: Optional[dict] = None) -> str:
    """Format a structured audit log entry."""
    ts = datetime.now(timezone.utc).isoformat()
    meta_str = str(metadata or {})
    return f"[{ts}] user={session.user_id} plan={session.plan} action={action} meta={meta_str}"


def list_active_plans() -> list[dict[str, object]]:
    """Return available subscription tiers."""
    return [
        {"id": "free", "price": 0, "tokens_per_month": 100_000},
        {"id": "pro", "price": 20, "tokens_per_month": 2_000_000},
        {"id": "team", "price": 45, "tokens_per_month": 10_000_000},
    ]
'''

_SAMPLE_LOG = "\n".join(
    ["\x1b[32m[INFO] Starting pytest session...\x1b[0m"]
    + ["[DEBUG] Loading fixture user_01 from sqlite cache"] * 40
    + [
        "FAILED tests/test_billing.py::test_webhook_signature - AssertionError: expected True got False",
        "Traceback (most recent call last):",
        "  File 'billing.py', line 25, in verify_webhook_signature",
        "    return _constant_time_compare(digest, signature)",
        "AssertionError: signature mismatch",
        "Exit code: 1",
    ]
)


@dataclass(frozen=True)
class BenchmarkResult:
    """Summary of baseline vs Guava token consumption."""

    backend: str
    ast_baseline_tokens: int
    ast_sliced_tokens: int
    ast_reduction_pct: float
    log_baseline_tokens: int
    log_trimmed_tokens: int
    log_reduction_pct: float
    history_baseline_tokens: int
    history_guava_tokens: int
    history_reduction_pct: float
    total_baseline_tokens: int
    total_guava_tokens: int
    total_reduction_pct: float
    baseline_cost_usd: float
    guava_cost_usd: float


def run_benchmark(turns_count: int = 15, pricing_key: str = "claude-sonnet") -> BenchmarkResult:
    """Run an end-to-end simulation comparing naive AI usage against Guava."""
    profiler = TokenProfiler()
    slicer = ASTSlicer(profiler=profiler)
    compressor = ContextCompressor()

    # 1. AST Slicing vs Full-File Dump
    slice_res = slicer.slice_symbols(
        _SAMPLE_MODULE,
        target_symbols=["verify_webhook_signature"],
        file_path="billing.py",
    )

    # 2. Log Trimming vs Raw Terminal Output
    trimmed_log = compressor.trim_logs(_SAMPLE_LOG, max_tail=8)
    log_cmp = profiler.compare([_SAMPLE_LOG], [trimmed_log])

    # 3. 15-Turn Conversation: Quadratic Replay vs 3-Tier Hybrid Memory
    turns = [
        (
            f"Turn {i}: Could you please check verify_webhook_signature in billing.py and fix the HMAC issue?",
            f"I inspected billing.py and updated verify_webhook_signature for case {i}. All edge cases handled cleanly.",
        )
        for i in range(1, turns_count + 1)
    ]
    naive_timeline = profiler.simulate_quadratic_history(turns, system_prompt_tokens=2000)
    history_baseline_tokens = naive_timeline[-1]["cumulative_tokens"]

    memory = HybridMemoryManager(working_window_size=2, profiler=profiler)
    memory.core_state.update(
        goal="Fix HMAC verification in billing.py",
        symbols=["verify_webhook_signature", "_constant_time_compare"],
        constraint="Preserve constant-time comparison",
    )
    guava_history_tokens = 0
    for u, a in turns:
        ctx = memory.build_context(u, top_k_recall=1)
        turn_in = 600 + profiler.count_tokens(ctx) + profiler.count_tokens(compressor.minify_prompt(u))
        turn_out = profiler.count_tokens(a) // 2  # diff-only / terse output mode
        guava_history_tokens += turn_in + turn_out
        memory.add_turn(u, a)
    memory.close()

    history_pct = round((history_baseline_tokens - guava_history_tokens) / history_baseline_tokens * 100, 2)

    total_base = slice_res.baseline_tokens + int(log_cmp["baseline_tokens"]) + history_baseline_tokens
    total_opt = slice_res.sliced_tokens + int(log_cmp["optimized_tokens"]) + guava_history_tokens
    total_pct = round((total_base - total_opt) / total_base * 100, 2)

    pricing = PRICING_PRESETS[pricing_key]
    base_cost = TokenBreakdown(input_tokens=total_base).estimate_cost_usd(pricing)
    guava_cost = TokenBreakdown(cached_input_tokens=int(total_opt * 0.4), input_tokens=int(total_opt * 0.6)).estimate_cost_usd(pricing)

    return BenchmarkResult(
        backend=profiler.backend,
        ast_baseline_tokens=slice_res.baseline_tokens,
        ast_sliced_tokens=slice_res.sliced_tokens,
        ast_reduction_pct=slice_res.reduction_pct,
        log_baseline_tokens=int(log_cmp["baseline_tokens"]),
        log_trimmed_tokens=int(log_cmp["optimized_tokens"]),
        log_reduction_pct=float(log_cmp["reduction_pct"]),
        history_baseline_tokens=history_baseline_tokens,
        history_guava_tokens=guava_history_tokens,
        history_reduction_pct=history_pct,
        total_baseline_tokens=total_base,
        total_guava_tokens=total_opt,
        total_reduction_pct=total_pct,
        baseline_cost_usd=round(base_cost, 4),
        guava_cost_usd=round(guava_cost, 4),
    )


def format_markdown_report(res: BenchmarkResult) -> str:
    """Format benchmark results as a clean Markdown table."""
    return (
        f"Tokenizer backend: `{res.backend}`\n\n"
        "| Optimization Layer | Baseline Tokens | Guava Tokens | Reduction |\n"
        "| :--- | ---: | ---: | ---: |\n"
        f"| AST Symbol Slicing (`billing.py`) | {res.ast_baseline_tokens:,} | {res.ast_sliced_tokens:,} | **{res.ast_reduction_pct:.1f}%** |\n"
        f"| Terminal Log Trimming | {res.log_baseline_tokens:,} | {res.log_trimmed_tokens:,} | **{res.log_reduction_pct:.1f}%** |\n"
        f"| 15-Turn Hybrid Memory | {res.history_baseline_tokens:,} | {res.history_guava_tokens:,} | **{res.history_reduction_pct:.1f}%** |\n"
        f"| **Total Session** | **{res.total_baseline_tokens:,}** | **{res.total_guava_tokens:,}** | **{res.total_reduction_pct:.1f}%** |\n\n"
        f"Estimated API cost (`claude-sonnet`): `${res.baseline_cost_usd:.4f}` -> `${res.guava_cost_usd:.4f}`"
    )
