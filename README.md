# Guava — Token Reduction Engine & Chat-Bar Pet

**Why use many token when few token do trick.**

Guava makes your AI agent **say less** and **read less**—while keeping your prompt untouched and your code exact.

## Core Modules ("Rocks")

| Module | What It Does | Implementation |
| :--- | :--- | :--- |
| **Say less** | Terse agent replies (`lite` / `/guava` / `/ultraguava` / `/megaguava`) with Auto-Clarity safety | [compressor.py](guava/compressor.py), [SKILL.md](skill/guava/SKILL.md) |
| **Read less** | Shrinks code (`ASTSlicer`), cross-file maps (`RepoGraph` PageRank), logs (`trim_logs`), and chat history (`HybridMemoryManager`) before the model reads them | [ast_slicer.py](guava/ast_slicer.py), [repo_graph.py](guava/repo_graph.py), [memory.py](guava/memory.py) |
| **Auto** | Complexity-based model tier router (`fast` / `standard` / `frontier`) + lazy tool search | [router.py](guava/router.py) |
| **Session & MCP** | Cache-aligned prompt builder + stdio JSON-RPC 2.0 MCP server | [session.py](guava/session.py), [mcp_server.py](guava/mcp_server.py) |
| **Profiler** | BPE token counter (`tiktoken` or `heuristic-bpe`) + 4-bucket cost calculator | [profiler.py](guava/profiler.py) |

## Quickstart

```bash
# Install skill & trigger rules for Antigravity, Claude Code, Codex, and Cursor
python -m guava.cli setup --target all

# Check active modules
python -m guava.cli status

# Toggle any module on/off
python -m guava.cli off read_less
python -m guava.cli on read_less

# Run unit tests & 10-case benchmark
python -m unittest discover -s tests -v
python -m guava.cli benchmark --cases 10
```

## Slash & Chat Triggers
- **`/guava`** (or `guava`) — Default terse mode (`full`)
- **`guava lite`** — Strip filler/hedging, keep normal grammar
- **`/ultraguava`** (or `guava ultra`) — Telegraphic fragments + arrows (`->`)
- **`/megaguava`** (or `guava mega`) — Ultra-dense symbolic compression
- **`stop guava`** / **`guava end`** / **`/normal`** — Restore full explanations

## Benchmark Results (10-Case Comparison: Without Guava vs. With Guava)

| # | Test Case | Without Guava (Tokens) | With Guava (Tokens) | Reduction | Cost Without | Cost With |
| ---: | :--- | ---: | ---: | ---: | ---: | ---: |
| 1 | Single-Function AST Slice | 690 | 245 | **64.5%** | `$0.00207` | `$0.00047` |
| 2 | 10-Turn Auth Debugging Chat | 16,595 | 6,540 | **60.6%** | `$0.04978` | `$0.01256` |
| 3 | Noisy Pytest Log Trimming | 758 | 138 | **81.8%** | `$0.00227` | `$0.00026` |
| 4 | Verbose Prompt Minification | 72 | 52 | **27.8%** | `$0.00022` | `$0.00010` |
| 5 | PageRank Repo Map (`guava/`) | 24,433 | 362 | **98.5%** | `$0.07330` | `$0.00069` |
| 6 | 20-Turn Feature Build Chat | 45,670 | 15,272 | **66.6%** | `$0.13701` | `$0.02932` |
| 7 | Lazy Tool Schema Loading (20 tools) | 1,763 | 296 | **83.2%** | `$0.00529` | `$0.00057` |
| 8 | Elided Signature View (`billing.py`) | 690 | 218 | **68.4%** | `$0.00207` | `$0.00042` |
| 9 | Session Handoff Export (15 turns) | 329 | 82 | **75.1%** | `$0.00099` | `$0.00016` |
| 10 | End-to-End `GuavaSession` Turn | 2,617 | 777 | **70.3%** | `$0.00785` | `$0.00149` |
| **All** | **Total Across 10 Cases** | **93,617** | **23,982** | **74.4%** | **`$0.2809`** | **`$0.0460`** |
