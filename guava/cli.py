"""Command-line interface for Guava (Caveman-style rocks: setup, status, on/off, slice, map, trim-log, benchmark)."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from guava.ast_slicer import ASTSlicer
from guava.benchmarks import (
    format_10_case_markdown,
    format_markdown_report,
    run_10_case_comparison,
    run_benchmark,
)
from guava.compressor import ContextCompressor
from guava.config import ROCKS, GuavaConfig
from guava.profiler import TokenProfiler


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="guava", description="Guava — Pure Caveman-style Token Reduction Engine")
    sub = parser.add_subparsers(dest="command", required=True)

    p_setup = sub.add_parser("setup", help="Install Guava skill & trigger rules for AI coding agents")
    p_setup.add_argument("--target", choices=["antigravity", "claude", "codex", "cursor", "all"], default="all")

    sub.add_parser("status", help="Show active Guava modules and voice level")

    p_on = sub.add_parser("on", help="Enable a Guava module")
    p_on.add_argument("module", choices=list(ROCKS))

    p_off = sub.add_parser("off", help="Disable a Guava module")
    p_off.add_argument("module", choices=list(ROCKS))

    p_prof = sub.add_parser("profile", help="Count tokens in a file")
    p_prof.add_argument("file", type=Path)

    p_slice = sub.add_parser("slice", help="Extract AST symbol slice from a Python file")
    p_slice.add_argument("file", type=Path)
    p_slice.add_argument("--symbols", nargs="+", required=True)

    p_map = sub.add_parser("map", help="Generate an elided AST repo map")
    p_map.add_argument("directory", type=Path, default=Path("."))

    p_log = sub.add_parser("trim-log", help="Trim repetitive noise from a log file")
    p_log.add_argument("file", type=Path)

    p_bench = sub.add_parser("benchmark", help="Run before-vs-after token reduction benchmark")
    p_bench.add_argument("--cases", type=int, choices=[3, 10], default=3)

    args = parser.parse_args(argv)
    profiler = TokenProfiler()

    if args.command == "setup":
        from scripts.install_agent import main as install_main
        return install_main(["--target", args.target])
    if args.command == "status":
        print(GuavaConfig.load().format_status())
    elif args.command == "on":
        cfg = GuavaConfig.load()
        cfg.set_rock(args.module, True)
        cfg.save()
        print(f"{args.module}: ON")
    elif args.command == "off":
        cfg = GuavaConfig.load()
        cfg.set_rock(args.module, False)
        cfg.save()
        print(f"{args.module}: OFF")
    elif args.command == "profile":
        text = args.file.read_text(encoding="utf-8")
        print(f"tokens={profiler.count_tokens(text)} backend={profiler.backend}")
    elif args.command == "slice":
        src = args.file.read_text(encoding="utf-8")
        res = ASTSlicer(profiler=profiler).slice_symbols(src, args.symbols, file_path=str(args.file))
        print(res.content)
        print(f"\n# Saved {res.reduction_pct}% ({res.baseline_tokens} -> {res.sliced_tokens} tokens)", file=sys.stderr)
    elif args.command == "map":
        print(ASTSlicer(profiler=profiler).build_repo_map(args.directory))
    elif args.command == "trim-log":
        raw = args.file.read_text(encoding="utf-8")
        print(ContextCompressor().trim_logs(raw))
    elif args.command == "benchmark":
        if args.cases == 10:
            print(format_10_case_markdown(run_10_case_comparison()))
        else:
            print(format_markdown_report(run_benchmark()))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
