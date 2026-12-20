"""Zero-dependency stdio MCP (Model Context Protocol) JSON-RPC 2.0 server for Guava."""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any

from guava.ast_slicer import ASTSlicer
from guava.compressor import ContextCompressor
from guava.memory import HybridMemoryManager
from guava.profiler import TokenProfiler

_TOOLS: list[dict[str, Any]] = [
    {
        "name": "guava_slice_file",
        "description": "Extract only target functions/classes and their imports/helpers from a Python file using AST slicing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string", "description": "Path to the Python file"},
                "symbols": {"type": "array", "items": {"type": "string"}, "description": "Target symbol names"},
            },
            "required": ["file_path", "symbols"],
        },
    },
    {
        "name": "guava_repo_map",
        "description": "Generate an elided AST repo map (signatures and classes only) for a directory.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "directory": {"type": "string", "description": "Root directory to map"},
                "max_files": {"type": "integer", "default": 30},
            },
            "required": ["directory"],
        },
    },
    {
        "name": "guava_trim_log",
        "description": "Strip ANSI codes, collapse repeated lines, and keep only key error/traceback frames from logs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "raw_log": {"type": "string"},
                "max_tail": {"type": "integer", "default": 12},
            },
            "required": ["raw_log"],
        },
    },
    {
        "name": "guava_count_tokens",
        "description": "Count tokens in text using Guava's TokenProfiler.",
        "inputSchema": {
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
        },
    },
    {
        "name": "guava_memory_handoff",
        "description": "Store a conversation turn or export a compact [GUAVA_HANDOFF] block.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["add", "recall", "handoff"]},
                "user_msg": {"type": "string"},
                "assistant_msg": {"type": "string"},
                "query": {"type": "string"},
            },
            "required": ["action"],
        },
    },
    {
        "name": "guava_budget_status",
        "description": "Calculate utilized vs remaining tokens against budget; auto-warns and shifts to Ultra mode when <40% remains.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "utilized_tokens": {"type": "integer", "description": "Tokens used so far in session"},
                "token_budget": {"type": "integer", "default": 100000},
            },
            "required": ["utilized_tokens"],
        },
    },
]


class GuavaMCPServer:
    """Lightweight stdio MCP server exposing Guava tools to Antigravity, Claude Code, and Cursor."""

    def __init__(self, db_path: str | Path = ":memory:", workspace_root: str | Path | None = None) -> None:
        self.profiler = TokenProfiler()
        self.slicer = ASTSlicer(profiler=self.profiler)
        self.compressor = ContextCompressor()
        self.memory = HybridMemoryManager(db_path=db_path, profiler=self.profiler)
        self.workspace_root = Path(workspace_root).resolve() if workspace_root is not None else None

    def _resolve_safe_path(self, raw_path: str) -> Path:
        candidate = Path(raw_path).resolve()
        if self.workspace_root is not None and not candidate.is_relative_to(self.workspace_root):
            raise PermissionError(f"Path '{raw_path}' escapes workspace_root '{self.workspace_root}'")
        return candidate

    def handle_request(self, req: dict[str, Any]) -> dict[str, Any] | None:
        """Process a single JSON-RPC 2.0 MCP request and return a response dict (or None for notifications)."""
        req_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params") or {}

        if method == "initialize":
            return self._ok(
                req_id,
                {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "guava-mcp", "version": "0.1.0"},
                },
            )
        if method == "notifications/initialized":
            return None
        if method == "tools/list":
            return self._ok(req_id, {"tools": _TOOLS})
        if method == "tools/call":
            return self._call_tool(req_id, params.get("name", ""), params.get("arguments") or {})

        return self._err(req_id, -32601, f"Method not found: {method}")

    def _call_tool(self, req_id: Any, name: str, args: dict[str, Any]) -> dict[str, Any]:
        try:
            if name == "guava_slice_file":
                safe_file = self._resolve_safe_path(args["file_path"])
                src = safe_file.read_text(encoding="utf-8")
                res = self.slicer.slice_symbols(src, args["symbols"], file_path=args["file_path"])
                text = f"{res.content}\n\n# Saved {res.reduction_pct}% ({res.baseline_tokens} -> {res.sliced_tokens} tokens)"
            elif name == "guava_repo_map":
                safe_dir = self._resolve_safe_path(args["directory"])
                text = self.slicer.build_repo_map(safe_dir, max_files=int(args.get("max_files", 30)))
            elif name == "guava_trim_log":
                text = self.compressor.trim_logs(args["raw_log"], max_tail=int(args.get("max_tail", 12)))
            elif name == "guava_count_tokens":
                count = self.profiler.count_tokens(args["text"])
                text = json.dumps({"tokens": count, "backend": self.profiler.backend})
            elif name == "guava_memory_handoff":
                action = args["action"]
                if action == "add":
                    self.memory.add_turn(args.get("user_msg", ""), args.get("assistant_msg", ""))
                    text = "Turn recorded."
                elif action == "recall":
                    text = json.dumps(self.memory.recall_archival(args.get("query", "")))
                elif action == "handoff":
                    text = self.memory.export_handoff()
                else:
                    return self._err(req_id, -32602, f"Unknown memory action: {action}")
            elif name == "guava_budget_status":
                budget = max(1, int(args.get("token_budget", 100_000)))
                used = max(0, int(args.get("utilized_tokens", 0)))
                rem = max(0, budget - used)
                rem_pct = round(rem / budget * 100.0, 2)
                warn = rem_pct < 40.0
                text = json.dumps(
                    {
                        "token_budget": budget,
                        "utilized_tokens": used,
                        "remaining_tokens": rem,
                        "remaining_pct": rem_pct,
                        "warning_triggered": warn,
                        "recommended_mode": "ultra" if warn else "full",
                        "prompt_for_super_ultra": warn,
                    }
                )
            else:
                return self._err(req_id, -32601, f"Unknown tool: {name}")

            return self._ok(req_id, {"content": [{"type": "text", "text": text}]})
        except PermissionError as exc:
            return self._err(req_id, -32602, str(exc))
        except Exception as exc:
            return self._ok(req_id, {"isError": True, "content": [{"type": "text", "text": str(exc)}]})

    @staticmethod
    def _ok(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    @staticmethod
    def _err(req_id: Any, code: int, message: str) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}

    def serve_stdio(self) -> None:
        """Run the newline-delimited JSON-RPC stdio loop."""
        for line in sys.stdin:
            raw = line.strip()
            if not raw:
                continue
            try:
                req = json.loads(raw)
                resp = self.handle_request(req)
                if resp is not None:
                    sys.stdout.write(json.dumps(resp) + "\n")
                    sys.stdout.flush()
            except json.JSONDecodeError as exc:
                sys.stdout.write(json.dumps(self._err(None, -32700, str(exc))) + "\n")
                sys.stdout.flush()


def main() -> int:
    server = GuavaMCPServer()
    try:
        server.serve_stdio()
    finally:
        server.memory.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
