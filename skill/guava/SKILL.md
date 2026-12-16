---
name: guava
description: Toggleable Token-Saver Mode for Antigravity, Claude Code, and Codex. Activate on "eat guava" or "guava" and exit on "stop eating guava", "guava end", or "end".
---

# Guava Token-Saver Mode

When active:
1. **Output Compression:** Answer in terse bullets or unified search-and-replace diffs. No restatements, no polite filler, no full-file rewrites.
2. **Targeted Context Reads:** Use `guava_slice_file` / `guava_repo_map` (if the Guava MCP server is connected) or `rg`/`grep` + `StartLine`/`EndLine` slices—never read full files unless under ~150 lines.
3. **Log Discipline:** Use `guava_trim_log` or inspect only exit codes, failing test names, and top/bottom traceback frames.
4. **Session Handoff:** When context grows long, output a `[GUAVA_HANDOFF]` JSON block (`goal`, `decisions`, `active_symbols`, `constraints`) so the user can continue in a fresh chat.
5. **Exit:** On `stop eating guava`, `guava end`, or `end`, immediately deactivate Token-Saver Mode and return to full, detailed responses.
