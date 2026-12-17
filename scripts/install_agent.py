"""One-command installer for Guava rules & skills across Antigravity, Claude Code, and Codex."""

from __future__ import annotations

import argparse
from pathlib import Path
import shutil

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILL_SRC = REPO_ROOT / "skill" / "guava" / "SKILL.md"
RULE_SRC = REPO_ROOT / "rules" / "guava-trigger.md"

_MARKER_START = "<!-- guava:begin -->"
_MARKER_END = "<!-- guava:end -->"


def _upsert_marked_block(target_file: Path, block: str) -> None:
    target_file.parent.mkdir(parents=True, exist_ok=True)
    wrapped = f"{_MARKER_START}\n{block.strip()}\n{_MARKER_END}\n"
    if not target_file.exists():
        target_file.write_text(wrapped, encoding="utf-8")
        return
    existing = target_file.read_text(encoding="utf-8")
    if _MARKER_START in existing and _MARKER_END in existing:
        before = existing.split(_MARKER_START, 1)[0]
        after = existing.split(_MARKER_END, 1)[1].lstrip("\n")
        target_file.write_text(before + wrapped + after, encoding="utf-8")
    else:
        sep = "\n\n" if existing and not existing.endswith("\n\n") else ""
        target_file.write_text(existing + sep + wrapped, encoding="utf-8")


def install_antigravity(home: Path) -> list[Path]:
    skill_dst = home / ".gemini" / "config" / "skills" / "guava" / "SKILL.md"
    rule_dst = home / ".gemini" / "config" / "rules" / "guava-trigger.md"
    skill_dst.parent.mkdir(parents=True, exist_ok=True)
    rule_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SKILL_SRC, skill_dst)
    shutil.copy2(RULE_SRC, rule_dst)
    return [skill_dst, rule_dst]


def install_claude(home: Path) -> list[Path]:
    claude_md = home / ".claude" / "CLAUDE.md"
    block = RULE_SRC.read_text(encoding="utf-8") + "\n\n" + SKILL_SRC.read_text(encoding="utf-8")
    _upsert_marked_block(claude_md, block)
    return [claude_md]


def install_codex(home: Path) -> list[Path]:
    agents_md = home / ".codex" / "AGENTS.md"
    block = RULE_SRC.read_text(encoding="utf-8") + "\n\n" + SKILL_SRC.read_text(encoding="utf-8")
    _upsert_marked_block(agents_md, block)
    return [agents_md]


def install_cursor(home: Path) -> list[Path]:
    cursor_rule = home / ".cursor" / "rules" / "guava.mdc"
    cursor_rule.parent.mkdir(parents=True, exist_ok=True)
    content = (
        "---\ndescription: Guava Token-Saver Mode (guava / guava end)\nalwaysApply: true\n---\n\n"
        + RULE_SRC.read_text(encoding="utf-8")
        + "\n\n"
        + SKILL_SRC.read_text(encoding="utf-8")
    )
    cursor_rule.write_text(content, encoding="utf-8")
    return [cursor_rule]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Install Guava triggers for AI coding agents.")
    parser.add_argument(
        "--target",
        choices=["antigravity", "claude", "codex", "cursor", "all"],
        default="all",
        help="Target AI coding tool",
    )
    args = parser.parse_args(argv)
    home = Path.home()

    installed: list[Path] = []
    if args.target in ("antigravity", "all"):
        installed.extend(install_antigravity(home))
    if args.target in ("claude", "all"):
        installed.extend(install_claude(home))
    if args.target in ("codex", "all"):
        installed.extend(install_codex(home))
    if args.target in ("cursor", "all"):
        installed.extend(install_cursor(home))

    for path in installed:
        print(f"Installed: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
