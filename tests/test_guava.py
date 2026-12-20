"""Unit tests for the Guava token reduction engine."""

import unittest

from guava.ast_slicer import ASTSlicer
from guava.benchmarks import run_10_case_comparison, run_benchmark
from guava.compressor import ContextCompressor
from guava.config import GuavaConfig
from guava.mcp_server import GuavaMCPServer
from guava.memory import HybridMemoryManager
from guava.profiler import PRICING_PRESETS, TokenBreakdown, TokenProfiler
from guava.repo_graph import RepoGraph
from guava.router import ComplexityRouter, LazyToolRegistry
from guava.semantic_cache import SemanticCache
from guava.session import GuavaSession
from guava.telemetry import TelemetryTracker


SAMPLE_CODE = """import math

def helper_square(x: int) -> int:
    return x * x

def compute_hypotenuse(a: int, b: int) -> float:
    return math.sqrt(helper_square(a) + helper_square(b))

def unrelated_huge_function() -> str:
    data = [str(i) for i in range(100)]
    return ",".join(data)
"""


class TestGuavaEngine(unittest.TestCase):
    def test_profiler_counts_and_cost(self) -> None:
        profiler = TokenProfiler()
        self.assertGreater(profiler.count_tokens("def hello_world(): return 42"), 0)
        breakdown = TokenBreakdown(input_tokens=1000, cached_input_tokens=2000, output_tokens=500)
        cost = breakdown.estimate_cost_usd(PRICING_PRESETS["claude-sonnet"])
        self.assertGreater(cost, 0.0)

        timeline = profiler.simulate_quadratic_history(
            [("q1", "a1"), ("q2", "a2"), ("q3", "a3")],
            system_prompt_tokens=100,
        )
        self.assertEqual(len(timeline), 3)
        self.assertGreater(timeline[2]["turn_input_tokens"], timeline[0]["turn_input_tokens"])

    def test_ast_slicer_extracts_target_and_helper(self) -> None:
        slicer = ASTSlicer()
        res = slicer.slice_symbols(SAMPLE_CODE, target_symbols=["compute_hypotenuse"], file_path="math_utils.py")
        self.assertIn("compute_hypotenuse", res.symbols_included)
        self.assertIn("helper_square", res.symbols_included)
        self.assertNotIn("unrelated_huge_function", res.content)
        self.assertLess(res.sliced_tokens, res.baseline_tokens)

        elided = slicer.elide_source(SAMPLE_CODE, file_path="math_utils.py")
        self.assertIn("def compute_hypotenuse(a: int, b: int) -> float: ...", elided)
        self.assertNotIn("range(100)", elided)

    def test_hybrid_memory_and_bm25_recall(self) -> None:
        mem = HybridMemoryManager(working_window_size=1)
        mem.core_state.update(goal="Build Guava", symbols=["ASTSlicer"])
        mem.add_turn("How does oauth_refresh work?", "oauth_refresh rotates JWT tokens.")
        mem.add_turn("Let's style the button", "Updated CSS padding.")
        recalled = mem.recall_archival("oauth_refresh JWT")
        self.assertEqual(len(recalled), 1)
        self.assertIn("oauth_refresh", recalled[0]["user"])
        self.assertIn("GUAVA_HANDOFF", mem.export_handoff())
        mem.close()

    def test_compressor_toggle_minify_and_logs(self) -> None:
        comp = ContextCompressor()
        active, cleaned = comp.handle_toggle("guava Could you please fix ```x = 1``` thanks!")
        self.assertTrue(active)
        minified = comp.minify_prompt(cleaned)
        self.assertIn("```x = 1```", minified)
        self.assertNotIn("please", minified.lower())

        active, _ = comp.handle_toggle("end")
        self.assertFalse(active)

        active, cleaned_lite = comp.handle_toggle("guava lite fix this bug")
        self.assertTrue(active)
        self.assertEqual(comp.intensity, "lite")
        self.assertEqual(cleaned_lite, "fix this bug")

        active, _ = comp.handle_toggle("guava end")
        self.assertFalse(active)
        self.assertEqual(comp.output_directive(), "")

        active, cleaned_ultra = comp.handle_toggle("/ultraguava optimize this")
        self.assertTrue(active)
        self.assertEqual(comp.intensity, "ultra")
        self.assertEqual(cleaned_ultra, "optimize this")
        self.assertIn("Guava-Ultra", comp.output_directive())

        active, cleaned_mega = comp.handle_toggle("/megaguava fix bug")
        self.assertTrue(active)
        self.assertEqual(comp.intensity, "mega")
        self.assertEqual(cleaned_mega, "fix bug")

        active, _ = comp.handle_toggle("stop guava")
        self.assertFalse(active)

        cfg = GuavaConfig()
        cfg.set_rock("read_less", False)
        self.assertFalse(cfg.read_less)
        self.assertIn("read_less    OFF", cfg.format_status())

        raw_log = "\n".join(["[DEBUG] heartbeat"] * 30 + ["AssertionError: boom", "Exit code: 1"])
        trimmed = comp.trim_logs(raw_log, max_tail=4)
        self.assertIn("repeated", trimmed)
        self.assertIn("AssertionError: boom", trimmed)

    def test_benchmark_achieves_major_reduction(self) -> None:
        res = run_benchmark(turns_count=15)
        self.assertGreater(res.ast_reduction_pct, 30.0)
        self.assertGreater(res.history_reduction_pct, 50.0)
        self.assertGreater(res.total_reduction_pct, 50.0)

    def test_guava_session_pipeline_toggle(self) -> None:
        session = GuavaSession(working_window_size=1)
        session.record_response("Old question about auth", "Old answer about auth")
        session.record_response("Recent question", "Recent answer")

        raw_log = "\n".join(["[DEBUG] tick"] * 25 + ["AssertionError: failed", "Exit code: 1"])
        turn = session.prepare_turn(
            "guava Could you please fix this?",
            file_path="guava/profiler.py",
            target_symbols=["TokenBreakdown"],
            raw_log=raw_log,
        )
        self.assertTrue(turn.compression_active)
        self.assertGreater(turn.tokens_saved, 0)
        self.assertLess(turn.optimized_tokens, turn.raw_tokens)

        off_turn = session.prepare_turn("end Explain everything in detail")
        self.assertFalse(off_turn.compression_active)
        session.close()

    def test_mcp_server_jsonrpc(self) -> None:
        server = GuavaMCPServer()
        init_resp = server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        self.assertIsNotNone(init_resp)
        self.assertEqual(init_resp["result"]["serverInfo"]["name"], "guava-mcp")

        tools_resp = server.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        tool_names = [t["name"] for t in tools_resp["result"]["tools"]]
        self.assertIn("guava_slice_file", tool_names)
        self.assertIn("guava_trim_log", tool_names)

        count_resp = server.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "guava_count_tokens", "arguments": {"text": "hello world"}},
            }
        )
        self.assertFalse(count_resp["result"].get("isError", False))
        server.memory.close()

    def test_repo_graph_pagerank_and_router(self) -> None:
        graph = RepoGraph()
        ranked = graph.rank_files("guava", seed_files=["session.py"])
        self.assertGreater(len(ranked), 0)
        self.assertEqual(ranked[0].rel_path, "session.py")

        budgeted = graph.build_budgeted_map("guava", seed_files=["session.py"], max_tokens=500)
        self.assertIn("session.py", budgeted)

        fast = ComplexityRouter.route("Summarize this JSON briefly", code_tokens=50)
        hard = ComplexityRouter.route("Debug distributed deadlock and refactor architecture", code_tokens=1200)
        self.assertEqual(fast.tier, "fast")
        self.assertEqual(hard.tier, "frontier")

        reg = LazyToolRegistry()
        reg.register({"name": "slice_ast", "description": "Extract AST function slice from Python file"})
        reg.register({"name": "trim_logs", "description": "Strip ANSI noise from terminal logs"})
        matches = reg.search("AST Python slice")
        self.assertEqual(matches[0]["name"], "slice_ast")

        cases = run_10_case_comparison()
        self.assertEqual(len(cases), 10)
        for case in cases:
            self.assertLess(case.guava_tokens, case.baseline_tokens)

    def test_v2_semantic_cache_telemetry_and_mcp_sandbox(self) -> None:
        cache = SemanticCache(similarity_threshold=0.80)
        cache.store("How to index PostgreSQL orders table", "Use CREATE INDEX CONCURRENTLY", model="sonnet")
        exact = cache.lookup("How to index PostgreSQL orders table", model="sonnet")
        self.assertIsNotNone(exact)
        self.assertEqual(exact.match_type, "exact")

        sem = cache.lookup("How to index PostgreSQL orders", model="sonnet")
        self.assertIsNotNone(sem)
        self.assertEqual(sem.match_type, "semantic")
        self.assertIsNone(cache.lookup("How to index PostgreSQL orders table", model="gpt-4o"))
        cache.close()

        tracker = TelemetryTracker()
        tracker.record(model="sonnet", prompt_tokens=100, completion_tokens=20, tokens_saved=80, cache_status="semantic", overhead_ms=4.2)
        tracker.record(model="sonnet", prompt_tokens=200, completion_tokens=50, tokens_saved=0, cache_status="miss", overhead_ms=11.5)
        summary = tracker.summary()
        self.assertEqual(summary["cache_hit_rate"], 50.0)
        self.assertEqual(summary["tokens_saved"], 80)

        mcp = GuavaMCPServer(workspace_root="guava")
        blocked = mcp.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 99,
                "method": "tools/call",
                "params": {"name": "guava_slice_file", "arguments": {"file_path": "../README.md", "symbols": ["x"]}},
            }
        )
        self.assertIn("error", blocked)
        self.assertEqual(blocked["error"]["code"], -32602)

        budget_resp = mcp.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 100,
                "method": "tools/call",
                "params": {"name": "guava_budget_status", "arguments": {"utilized_tokens": 70000, "token_budget": 100000}},
            }
        )
        budget_data = budget_resp["result"]["content"][0]["text"]
        self.assertIn('"warning_triggered": true', budget_data)
        self.assertIn('"recommended_mode": "ultra"', budget_data)
        mcp.memory.close()

    def test_budget_below_40_auto_shifts_to_ultra_and_super_ultra(self) -> None:
        cfg = GuavaConfig(token_budget=1000, warn_below_pct=40.0)
        sess = GuavaSession(config=cfg)
        sess.utilized_tokens = 650  # 35% remaining (<40%)
        turn = sess.prepare_turn("fix bug in parser")
        self.assertTrue(turn.compression_active)
        self.assertIsNotNone(turn.budget)
        self.assertTrue(turn.budget.warning_triggered)
        self.assertEqual(turn.budget.active_mode, "ultra")
        self.assertIn("1-2 sentences", turn.payload.render())

        comp = ContextCompressor()
        active, cleaned = comp.handle_toggle("/superultraguava patch auth")
        self.assertTrue(active)
        self.assertEqual(comp.intensity, "super_ultra")
        self.assertEqual(cleaned, "patch auth")
        self.assertIn("Guava-SuperUltra", comp.output_directive())
        sess.close()


if __name__ == "__main__":
    unittest.main()
