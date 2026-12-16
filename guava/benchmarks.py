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


@dataclass(frozen=True)
class CaseComparison:
    """Single before-vs-after test case comparing Without Guava vs With Guava."""

    case_id: int
    name: str
    baseline_tokens: int
    guava_tokens: int
    reduction_pct: float
    baseline_cost_usd: float
    guava_cost_usd: float


def run_10_case_comparison(pricing_key: str = "claude-sonnet") -> list[CaseComparison]:
    """Run 10 distinct With-Guava vs Without-Guava test cases and measure tokens & cost."""
    from guava.repo_graph import RepoGraph
    from guava.router import LazyToolRegistry
    from guava.session import GuavaSession

    profiler = TokenProfiler()
    slicer = ASTSlicer(profiler=profiler)
    compressor = ContextCompressor()
    pricing = PRICING_PRESETS[pricing_key]
    cases: list[CaseComparison] = []

    def record(cid: int, name: str, base_tok: int, opt_tok: int) -> None:
        pct = round(((base_tok - opt_tok) / base_tok * 100.0) if base_tok > 0 else 0.0, 1)
        b_cost = round(TokenBreakdown(input_tokens=base_tok).estimate_cost_usd(pricing), 5)
        g_cost = round(
            TokenBreakdown(
                cached_input_tokens=int(opt_tok * 0.4),
                input_tokens=int(opt_tok * 0.6),
            ).estimate_cost_usd(pricing),
            5,
        )
        cases.append(CaseComparison(cid, name, base_tok, opt_tok, pct, b_cost, g_cost))

    # 1. Single-function AST slice vs full file
    s1 = slicer.slice_symbols(_SAMPLE_MODULE, ["verify_webhook_signature"], file_path="billing.py")
    record(1, "Single-Function AST Slice", s1.baseline_tokens, s1.sliced_tokens)

    # 2. 10-turn auth debugging conversation
    turns_10 = [
        (f"Turn {i}: Please check verify_webhook_signature in billing.py", f"Checked case {i} in billing.py.")
        for i in range(1, 11)
    ]
    base_10 = profiler.simulate_quadratic_history(turns_10, system_prompt_tokens=1500)[-1]["cumulative_tokens"]
    mem_10 = HybridMemoryManager(working_window_size=2, profiler=profiler)
    mem_10.core_state.update(goal="Debug HMAC auth", symbols=["verify_webhook_signature"])
    opt_10 = 0
    for u, a in turns_10:
        opt_10 += 500 + profiler.count_tokens(mem_10.build_context(u, top_k_recall=1)) + profiler.count_tokens(compressor.minify_prompt(u))
        mem_10.add_turn(u, a)
    mem_10.close()
    record(2, "10-Turn Auth Debugging Chat", base_10, opt_10)

    # 3. Noisy pytest failure log trimming
    trimmed_log = compressor.trim_logs(_SAMPLE_LOG, max_tail=8)
    record(3, "Noisy Pytest Log Trimming", profiler.count_tokens(_SAMPLE_LOG), profiler.count_tokens(trimmed_log))

    # 4. Polite verbose prompt minification (preserving code fence)
    verbose_prompt = (
        "Hi there Antigravity, could you please help me refactor this function? "
        "I would like you to optimize it carefully. Thank you so much!\n"
        "```python\ndef add(a: int, b: int) -> int:\n    return a + b\n```"
    )
    record(4, "Verbose Prompt Minification", profiler.count_tokens(verbose_prompt), profiler.count_tokens(compressor.minify_prompt(verbose_prompt)))

    # 5. Multi-file repo context (full guava/*.py vs PageRank budgeted map)
    from pathlib import Path
    full_repo_tokens = sum(profiler.count_tokens(p.read_text(encoding="utf-8")) for p in sorted(Path("guava").glob("*.py")))
    ranked_map = RepoGraph(profiler=profiler).build_budgeted_map("guava", seed_files=["session.py"], max_tokens=500)
    record(5, "PageRank Repo Map (guava/)", full_repo_tokens, profiler.count_tokens(ranked_map))

    # 6. 20-turn feature build conversation
    turns_20 = [
        (f"Step {i}: Update calculate_monthly_invoice and test edge cases", f"Updated step {i} and verified tests.")
        for i in range(1, 21)
    ]
    base_20 = profiler.simulate_quadratic_history(turns_20, system_prompt_tokens=2000)[-1]["cumulative_tokens"]
    mem_20 = HybridMemoryManager(working_window_size=2, profiler=profiler)
    mem_20.core_state.update(goal="Build invoice feature", symbols=["calculate_monthly_invoice"])
    opt_20 = 0
    for u, a in turns_20:
        opt_20 += 600 + profiler.count_tokens(mem_20.build_context(u, top_k_recall=1)) + profiler.count_tokens(compressor.minify_prompt(u))
        mem_20.add_turn(u, a)
    mem_20.close()
    record(6, "20-Turn Feature Build Chat", base_20, opt_20)

    # 7. Tool schema overhead (20 eager schemas vs LazyToolRegistry top-2)
    import json
    reg = LazyToolRegistry()
    all_schemas = [
        {"name": f"tool_{i}", "description": f"Execute domain action {i} on {'ast python slice' if i < 2 else 'database record'}", "inputSchema": {"type": "object", "properties": {"x": {"type": "string"}, "y": {"type": "integer"}}}}
        for i in range(20)
    ]
    for s in all_schemas:
        reg.register(s)
    eager_tok = profiler.count_tokens(json.dumps(all_schemas))
    lazy_tok = profiler.count_tokens(json.dumps([LazyToolRegistry.META_TOOL_SCHEMA] + reg.search("ast python slice", top_k=2)))
    record(7, "Lazy Tool Schema Loading (20 tools)", eager_tok, lazy_tok)

    # 8. Elided class/signature view vs full module
    elided = slicer.elide_source(_SAMPLE_MODULE, file_path="billing.py")
    record(8, "Elided Signature View (billing.py)", profiler.count_tokens(_SAMPLE_MODULE), profiler.count_tokens(elided))

    # 9. Session handoff export vs 15-turn raw transcript
    turns_15 = [(f"Q{i}: Check billing.py", f"A{i}: Verified billing.py") for i in range(1, 16)]
    raw_15 = "\n".join(f"U: {u}\nA: {a}" for u, a in turns_15)
    mem_15 = HybridMemoryManager(working_window_size=2, profiler=profiler)
    mem_15.core_state.update(goal="Audit billing.py", decision="Use HMAC-SHA256", symbols=["verify_webhook_signature"])
    for u, a in turns_15:
        mem_15.add_turn(u, a)
    handoff = mem_15.export_handoff()
    mem_15.close()
    record(9, "Session Handoff Export (15 turns)", profiler.count_tokens(raw_15), profiler.count_tokens(handoff))

    # 10. End-to-end GuavaSession live coding turn
    sess = GuavaSession(working_window_size=1)
    sess.record_response("Earlier we discussed TokenBreakdown pricing", "TokenBreakdown tracks 4 buckets.")
    sess.record_response("Now inspect profiler.py", "Ready to inspect profiler.py.")
    prep = sess.prepare_turn(
        "guava Could you please update TokenBreakdown?",
        file_path="guava/profiler.py",
        target_symbols=["TokenBreakdown"],
        raw_log=_SAMPLE_LOG,
    )
    sess.close()
    record(10, "End-to-End GuavaSession Turn", prep.raw_tokens, prep.optimized_tokens)

    return cases


def format_10_case_markdown(cases: list[CaseComparison]) -> str:
    """Format the 10-case comparison as a Markdown table."""
    lines = [
        "| # | Test Case | Without Guava (Tokens) | With Guava (Tokens) | Reduction | Cost Without | Cost With |",
        "| ---: | :--- | ---: | ---: | ---: | ---: | ---: |",
    ]
    total_base = 0
    total_opt = 0
    total_b_cost = 0.0
    total_g_cost = 0.0
    for c in cases:
        total_base += c.baseline_tokens
        total_opt += c.guava_tokens
        total_b_cost += c.baseline_cost_usd
        total_g_cost += c.guava_cost_usd
        lines.append(
            f"| {c.case_id} | {c.name} | {c.baseline_tokens:,} | {c.guava_tokens:,} | **{c.reduction_pct:.1f}%** | `${c.baseline_cost_usd:.5f}` | `${c.guava_cost_usd:.5f}` |"
        )
    total_pct = round((total_base - total_opt) / total_base * 100.0, 1) if total_base else 0.0
    lines.append(
        f"| **All** | **Total Across 10 Cases** | **{total_base:,}** | **{total_opt:,}** | **{total_pct:.1f}%** | **`${total_b_cost:.4f}`** | **`${total_g_cost:.4f}`** |"
    )
    return "\n".join(lines)
