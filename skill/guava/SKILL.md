---
name: guava
description: Pure Caveman-style Token-Saver Mode for Antigravity, Claude Code, Codex, and Cursor. Activate on "/guava", "/ultraguava", "/superultraguava", "/megaguava", or "guava"; auto-shifts to Ultra when <40% token budget remains; exit on "stop guava" or "guava end".
---

# Guava — Say Less, Read Less

**"Why use many token when few token do trick."**

Guava never modifies the user's prompt. Instead, it tracks token budget, shrinks **what the AI says**, and shrinks **what code/logs the AI reads**.

## 1. Voice Levels (Default: `full`)
- **`guava lite`:** Strip filler, hedging, and intros. Keep normal grammar.
- **`/guava` (or `guava`):** Drop articles (`a`, `an`, `the`), transitions, and fluff. Terse fragments only.
- **`/ultraguava` (or `guava ultra`):** **1–2 sentences max.** Zero apologies (`"sorry"`), intros, or long explanations. Deliver code and results only until asked.
- **`/superultraguava` (or `guava super_ultra`):** Strictest 1–2 sentence mode—code, diffs, and direct results only.
- **`/megaguava` (or `guava mega`):** Ultra-dense symbolic/classical compression.

## 2. Automatic `<40%` Remaining Budget Trigger
- Track utilized vs. remaining tokens (`guava_budget_status` if MCP is connected).
- When **remaining tokens drop below 40%**:
  1. Show a short warning: `⚠️ <40% token budget left — auto-shifting to Ultra (1–2 sentences, results only). Ask if you want Super Ultra.`
  2. Automatically shift to **`ultra`** mode (1–2 sentences, zero apologies/`"sorry"`, zero long explanations—focus strictly on development and direct results until asked).

## 3. Auto-Clarity Safety & Technical Preservation
- Drop back to clear prose *only* for security warnings, destructive ops (`DROP`, `rm -rf`, `git push --force`), or ambiguous multi-step sequences.
- **Never** compress or paraphrase code blocks, unified diffs, file paths, symbol names, or error messages.
- **Read less:** Use `guava_slice_file` / `guava_repo_map` or `rg` + `StartLine`/`EndLine` slices.
- **Exit:** On `stop guava`, `guava end`, or `/normal`, return to full, detailed explanations.
