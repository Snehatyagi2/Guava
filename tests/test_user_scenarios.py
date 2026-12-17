"""User-facing scenario tests for Guava CLI, voice levels, slicing, config, session, and MCP."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest

from guava.ast_slicer import ASTSlicer
from guava.cli import main as cli_main
from guava.compressor import ContextCompressor, PromptPayload
from guava.config import ROCKS, GuavaConfig
from guava.mcp_server import GuavaMCPServer
from guava.memory import HybridMemoryManager
from guava.repo_graph import RepoGraph
from guava.router import ComplexityRouter, LazyToolRegistry
from guava.session import GuavaSession


SAMPLE_SERVICE = """import os

class AuthService:
    def __init__(self, secret: str) -> None:
        self.secret = secret

    def verify(self, token: str) -> bool:
        return token == self.secret

def format_user(name: str) -> str:
    return name.strip().lower()

def greet_user(name: str) -> str:
    clean = format_user(name)
    return f"hi {clean}"

def unused_report() -> str:
    rows = [f"row_{i}_payload_data" for i in range(50)]
    summary = " | ".join(rows)
    header = "id,name,status,created_at,updated_at"
    footer = "total_rows=" + str(len(rows))
    return "\\n".join([header, summary, footer])
"""


class TestUserVoiceAndPromptWorkflows(unittest.TestCase):
    def test_all_voice_triggers_and_exits(self) -> None:
        comp = ContextCompressor()

        cases = [
            ("/guava explain auth", True, "full", "explain auth"),
            ("guava lite check tests", True, "lite", "check tests"),
            ("/ultraguava trace bug", True, "ultra", "trace bug"),
            ("/megaguava diff main", True, "mega", "diff main"),
        ]
        for msg, exp_active, exp_level, exp_query in cases:
            active, cleaned = comp.handle_toggle(msg)
            self.assertEqual(active, exp_active)
            self.assertEqual(comp.intensity, exp_level)
            self.assertEqual(cleaned, exp_query)
            self.assertTrue(comp.output_directive().startswith("[Guava-"))

        for exit_msg in ("stop guava", "guava end", "/normal", "end"):
            comp.handle_toggle("/guava")
            active, _ = comp.handle_toggle(f"{exit_msg} resume normal")
            self.assertFalse(active)
            self.assertEqual(comp.output_directive(), "")

    def test_minify_preserves_code_fences_and_strips_filler(self) -> None:
        comp = ContextCompressor()
        prompt = (
            "Hello assistant, could you please review this:\n"
            "```python\n"
            "# please keep this comment verbatim\n"
            "def f(): return 'thanks'\n"
            "```\n"
            "Thank you so much!"
        )
        minified = comp.minify_prompt(prompt)
        self.assertIn("# please keep this comment verbatim", minified)
        self.assertIn("def f(): return 'thanks'", minified)
        self.assertNotIn("could you please", minified.lower())
        self.assertNotIn("thank you so much", minified.lower())

    def test_trim_logs_strips_ansi_and_collapses_noise(self) -> None:
        raw = "\n".join(
            ["\x1b[32m[INFO] polling...\x1b[0m"] * 15
            + ["\x1b[31mTraceback (most recent call last):\x1b[0m", "ValueError: bad token", "Exit code: 1"]
        )
        trimmed = ContextCompressor.trim_logs(raw, max_tail=4)
        self.assertNotIn("\x1b[", trimmed)
        self.assertIn("repeated", trimmed)
        self.assertIn("ValueError: bad token", trimmed)

    def test_prompt_payload_cache_alignment(self) -> None:
        payload = PromptPayload(static_prefix="SYSTEM_RULES", dynamic_suffix="USER_QUERY")
        rendered = payload.render()
        self.assertTrue(rendered.startswith("SYSTEM_RULES"))
        self.assertTrue(rendered.endswith("USER_QUERY"))
        self.assertEqual(PromptPayload(static_prefix="ONLY_SYS", dynamic_suffix="").render(), "ONLY_SYS")


class TestUserCodeAndRepoWorkflows(unittest.TestCase):
    def test_ast_slicer_handles_classes_helpers_and_missing_symbols(self) -> None:
        slicer = ASTSlicer()
        res = slicer.slice_symbols(
            SAMPLE_SERVICE,
            target_symbols=["greet_user", "AuthService", "does_not_exist"],
            file_path="service.py",
        )
        self.assertIn("greet_user", res.symbols_included)
        self.assertIn("format_user", res.symbols_included)
        self.assertIn("AuthService", res.symbols_included)
        self.assertNotIn("does_not_exist", res.symbols_included)
        self.assertNotIn("unused_report", res.content)

        elided = slicer.elide_source(SAMPLE_SERVICE, file_path="service.py")
        self.assertIn("class AuthService:", elided)
        self.assertIn("def verify(self, token: str) -> bool: ...", elided)

    def test_repo_graph_budget_and_router_tiers(self) -> None:
        graph = RepoGraph()
        budgeted = graph.build_budgeted_map("guava", seed_files=["cli.py"], max_tokens=250)
        self.assertIn("cli.py", budgeted)

        fast = ComplexityRouter.route("Format JSON", code_tokens=20)
        frontier = ComplexityRouter.route("Debug distributed race condition and refactor schema", code_tokens=1500)
        self.assertEqual(fast.tier, "fast")
        self.assertEqual(frontier.tier, "frontier")

        reg = LazyToolRegistry()
        reg.register({"name": "slice", "description": "Slice Python AST symbols"})
        reg.register({"name": "trim", "description": "Trim ANSI terminal logs"})
        reg.register({"name": "profile", "description": "Count BPE tokens in files"})
        hits = reg.search("BPE tokens", top_k=1)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["name"], "profile")


class TestUserConfigAndSessionWorkflows(unittest.TestCase):
    def test_config_roundtrip_and_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.json"
            cfg = GuavaConfig(say_less=True, read_less=False, voice_level="ultra")
            cfg.save(cfg_path)

            loaded = GuavaConfig.load(cfg_path)
            self.assertTrue(loaded.say_less)
            self.assertFalse(loaded.read_less)
            self.assertEqual(loaded.voice_level, "ultra")

            cfg_path.write_text("{bad json", encoding="utf-8")
            fallback = GuavaConfig.load(cfg_path)
            self.assertEqual(fallback.voice_level, "full")
            for rock in ROCKS:
                self.assertTrue(getattr(fallback, rock))

            with self.assertRaises(ValueError):
                cfg.set_rock("unknown_rock", False)

    def test_session_respects_rock_toggles_and_elides_without_symbols(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sample_file = Path(tmp) / "sample.py"
            sample_file.write_text(SAMPLE_SERVICE, encoding="utf-8")

            cfg_no_read = GuavaConfig(say_less=True, read_less=False)
            session = GuavaSession(config=cfg_no_read)
            turn_full = session.prepare_turn("/guava inspect file", file_path=sample_file)
            self.assertIn("unused_report", turn_full.payload.dynamic_suffix)
            session.close()

            cfg_read = GuavaConfig(say_less=True, read_less=True)
            session_read = GuavaSession(config=cfg_read)
            turn_elided = session_read.prepare_turn("/guava inspect file", file_path=sample_file)
            self.assertIn("def unused_report() -> str: ...", turn_elided.payload.dynamic_suffix)
            self.assertLess(turn_elided.optimized_tokens, turn_elided.raw_tokens)
            session_read.close()

    def test_memory_handoff_roundtrip(self) -> None:
        mem = HybridMemoryManager(working_window_size=1)
        mem.core_state.update(goal="Test handoff", decision="Use ASTSlicer", symbols=["main"])
        mem.add_turn("How does CLI work?", "CLI dispatches subcommands.")
        mem.add_turn("Next task?", "Run tests.")
        handoff = mem.export_handoff()
        self.assertIn("[GUAVA_HANDOFF]", handoff)
        self.assertIn("Test handoff", handoff)
        self.assertEqual(len(mem.recall_archival("CLI subcommands")), 1)
        mem.close()


class TestUserCLIAndMCPWorkflows(unittest.TestCase):
    def test_cli_subcommands_on_temp_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            py_file = tmp_dir / "service.py"
            py_file.write_text(SAMPLE_SERVICE, encoding="utf-8")
            log_file = tmp_dir / "run.log"
            log_file.write_text("\n".join(["[DEBUG] ok"] * 10 + ["AssertionError: fail"]), encoding="utf-8")

            for argv in (
                ["profile", str(py_file)],
                ["slice", str(py_file), "--symbols", "greet_user"],
                ["map", str(tmp_dir)],
                ["trim-log", str(log_file)],
                ["benchmark", "--cases", "3"],
            ):
                out, err = io.StringIO(), io.StringIO()
                with redirect_stdout(out), redirect_stderr(err):
                    rc = cli_main(argv)
                self.assertEqual(rc, 0)
                self.assertTrue(out.getvalue().strip())

    def test_mcp_server_all_tools_and_error_handling(self) -> None:
        server = GuavaMCPServer()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                py_file = Path(tmp) / "service.py"
                py_file.write_text(SAMPLE_SERVICE, encoding="utf-8")

                slice_resp = server.handle_request(
                    {
                        "jsonrpc": "2.0",
                        "id": 10,
                        "method": "tools/call",
                        "params": {
                            "name": "guava_slice_file",
                            "arguments": {"file_path": str(py_file), "symbols": ["greet_user"]},
                        },
                    }
                )
                self.assertFalse(slice_resp["result"].get("isError", False))
                self.assertIn("format_user", slice_resp["result"]["content"][0]["text"])

                map_resp = server.handle_request(
                    {
                        "jsonrpc": "2.0",
                        "id": 11,
                        "method": "tools/call",
                        "params": {"name": "guava_repo_map", "arguments": {"directory": tmp}},
                    }
                )
                self.assertIn("service.py", map_resp["result"]["content"][0]["text"])

            trim_resp = server.handle_request(
                {
                    "jsonrpc": "2.0",
                    "id": 12,
                    "method": "tools/call",
                    "params": {"name": "guava_trim_log", "arguments": {"raw_log": "ok\nok\nok\nError: x"}},
                }
            )
            self.assertIn("Error: x", trim_resp["result"]["content"][0]["text"])

            server.handle_request(
                {
                    "jsonrpc": "2.0",
                    "id": 13,
                    "method": "tools/call",
                    "params": {
                        "name": "guava_memory_handoff",
                        "arguments": {"action": "add", "user_msg": "Fix auth", "assistant_msg": "Patched token check"},
                    },
                }
            )
            handoff_resp = server.handle_request(
                {
                    "jsonrpc": "2.0",
                    "id": 14,
                    "method": "tools/call",
                    "params": {"name": "guava_memory_handoff", "arguments": {"action": "handoff"}},
                }
            )
            self.assertIn("GUAVA_HANDOFF", handoff_resp["result"]["content"][0]["text"])

            err_resp = server.handle_request(
                {
                    "jsonrpc": "2.0",
                    "id": 15,
                    "method": "tools/call",
                    "params": {"name": "nonexistent_tool", "arguments": {}},
                }
            )
            self.assertIn("error", err_resp)
            self.assertEqual(err_resp["error"]["code"], -32601)
        finally:
            server.memory.close()


if __name__ == "__main__":
    unittest.main()
