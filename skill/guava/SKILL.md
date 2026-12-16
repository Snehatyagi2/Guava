---
name: guava
description: Toggleable Token-Saver Mode for coding and chat workflows. Activate on "guava" and exit on "end".
---

# Guava Token-Saver Mode

When active:
1. **Output Compression:** Answer in terse bullets or unified search-and-replace diffs. No restatements, no polite filler, no full-file rewrites.
2. **Targeted Context Reads:** Search (`rg`/`grep`) before reading; read only required line ranges (`StartLine`/`EndLine`) or AST slices—never full files unless under ~150 lines.
3. **Log Discipline:** Inspect only exit codes, failing test names, and top/bottom traceback frames.
4. **Session Handoff:** When context grows long, output a `[GUAVA_HANDOFF]` JSON block (`goal`, `decisions`, `active_symbols`, `constraints`) so the user can continue in a fresh chat.
5. **Exit:** On `end` or `guava end`, immediately deactivate Token-Saver Mode and return to full, detailed responses.
