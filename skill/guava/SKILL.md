---
name: guava
description: Pure Caveman-style Token-Saver Mode for Antigravity, Claude Code, Codex, and Cursor. Activate on "/guava", "/ultraguava", "/megaguava", or "guava"; exit on "stop guava" or "guava end".
---

# Guava — Say Less, Read Less

**"Why use many token when few token do trick."**

Guava never modifies the user's prompt. Instead, it shrinks **what the AI says** and **what code/logs the AI reads**.

## 1. Voice Levels (Default: `full`)
- **`guava lite`:** Strip filler, hedging, and intros. Keep normal grammar.
- **`/guava` (or `guava`):** Drop articles (`a`, `an`, `the`), transitions, and fluff. Terse fragments only.
- **`/ultraguava` (or `guava ultra`):** Maximum telegraphic density—fragments, abbreviations (`fn`, `db`, `cfg`), and arrows (`->`).
- **`/megaguava` (or `guava mega`):** Ultra-dense symbolic/classical compression.

## 2. Auto-Clarity Safety (Mandatory Override)
Automatically drop back to normal, clear prose for:
- Security warnings or vulnerability explanations
- Irreversible / destructive actions (`DROP`, `rm -rf`, `git push --force`)
- Ambiguous multi-step sequences where brevity could cause user error
Resume Guava mode immediately after.

## 3. Strict Technical Preservation & Read-Less Discipline
- **Never** compress or paraphrase code blocks, unified diffs, file paths, symbol names, or error messages.
- **Read less:** Use `guava_slice_file` / `guava_repo_map` (if Guava MCP is connected) or `rg` + `StartLine`/`EndLine` slices—never read full files unless under ~150 lines.
- **Logs:** Use `guava_trim_log` or inspect only exit codes, failing test names, and top/bottom traceback frames.
- **Exit:** On `stop guava`, `guava end`, or `/normal`, immediately return to full, detailed explanations.
