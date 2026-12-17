# Guava — Token Profiler, AST Context Slicer & Hybrid Memory Engine

**Guava** is a modular Python engine and toggleable AI coding skill (`guava` / `end`) designed to eliminate the four largest token drains in LLM workflows:

1. **Unbounded Conversation History ($O(N^2)$ Replay)** → Solved via a **3-Tier Hybrid Memory Engine** (Working Window + Incremental JSON Core State + SQLite BM25 Archival Recall).
2. **Full-File Dumps & Raw Context Bloat** → Solved via **AST Symbol Slicing & Elided Repo Maps** (extracting only target functions, imports, and direct helper dependencies).
3. **Verbose Prompts & Noisy Logs** → Solved via **Deterministic Input Minification**, **ANSI/Duplicate Log Trimming**, and **Diff-Only Output Mode**.
4. **Uncached Prefixes & Tool Schema Overhead** → Solved via **Cache-Aligned Prompt Construction** (static prefix first, dynamic context last) and a **Toggleable Skill/Rule** (`guava` / `end`).

## Architecture

```mermaid
flowchart LR
    U["User Prompt + Toggle ('guava' / 'end')"] --> C["ContextCompressor<br/>(Minify + Log Trim)"]
    U --> M["HybridMemoryManager<br/>(Working + Core JSON + SQLite BM25)"]
    F["Source Files"] --> A["ASTSlicer<br/>(Elided Map + Symbol Slice)"]
    C --> P["Cache-Aligned Payload<br/>(Static Prefix -> Dynamic Suffix)"]
    M --> P
    A --> P
    P --> T["TokenProfiler<br/>(BPE Count + 4-Bucket Cost)"]
```

## Benchmark Results (10-Case Comparison: Without Guava vs. With Guava)

Measured by `python -m guava.cli benchmark --cases 10` (`heuristic-bpe` backend, `claude-sonnet` pricing preset):

| # | Test Case | Without Guava (Tokens) | With Guava (Tokens) | Reduction | Cost Without | Cost With |
| ---: | :--- | ---: | ---: | ---: | ---: | ---: |
| 1 | Single-Function AST Slice | 690 | 245 | **64.5%** | `$0.00207` | `$0.00047` |
| 2 | 10-Turn Auth Debugging Chat | 16,595 | 6,540 | **60.6%** | `$0.04978` | `$0.01256` |
| 3 | Noisy Pytest Log Trimming | 758 | 138 | **81.8%** | `$0.00227` | `$0.00026` |
| 4 | Verbose Prompt Minification | 72 | 52 | **27.8%** | `$0.00022` | `$0.00010` |
| 5 | PageRank Repo Map (`guava/`) | 22,187 | 318 | **98.6%** | `$0.06656` | `$0.00061` |
| 6 | 20-Turn Feature Build Chat | 45,670 | 15,272 | **66.6%** | `$0.13701` | `$0.02932` |
| 7 | Lazy Tool Schema Loading (20 tools) | 1,763 | 296 | **83.2%** | `$0.00529` | `$0.00057` |
| 8 | Elided Signature View (`billing.py`) | 690 | 218 | **68.4%** | `$0.00207` | `$0.00042` |
| 9 | Session Handoff Export (15 turns) | 329 | 82 | **75.1%** | `$0.00099` | `$0.00016` |
| 10 | End-to-End `GuavaSession` Turn | 2,617 | 725 | **72.3%** | `$0.00785` | `$0.00139` |
| **All** | **Total Across 10 Cases** | **91,371** | **23,886** | **73.9%** | **`$0.2741`** | **`$0.0459`** |

## Quickstart

```bash
# Run unit tests
python -m unittest discover -s tests -v

# Run token-reduction benchmark
python -m guava.cli benchmark

# Slice only a target symbol and its dependencies from a Python file
python -m guava.cli slice guava/benchmarks.py --symbols run_benchmark

# Generate an elided AST repo map
python -m guava.cli map guava
```

Optional BPE & Tree-sitter extras:
```bash
pip install -e ".[all]"
```

## Toggleable Skill & Live MCP Server (`guava` / `guava end`)
Install Guava across **Antigravity**, **Claude Code**, and **Codex** in one command (like Code Red):
```bash
python scripts/install_agent.py --target all
```
- Type **`guava`** (or `guava lite` / `guava full` / `guava ultra`) to enable Token-Saver Mode (terse answers, diff-only edits, targeted reads).
- Type **`guava end`** (or `end`) to restore full, detailed explanations.

To let Antigravity, Claude Code, or Cursor call Guava's AST slicer, log trimmer, and memory tools live, register the zero-dependency stdio MCP server:
```json
{
  "mcpServers": {
    "guava": {
      "command": "python",
      "args": ["-m", "guava.mcp_server"]
    }
  }
}
```

## Chrome Extension (ChatGPT, Claude & Gemini Web Overlay)
Load the Manifest V3 extension in `extension/` for a floating `Guava: ON/OFF` pill with live token counting and one-click prompt minification:
1. Open `chrome://extensions` and enable **Developer mode**.
2. Click **Load unpacked** and select the `extension/` folder.
3. Visit `chatgpt.com`, `claude.ai`, or `gemini.google.com` and type `guava` (or click the pill) to toggle compression; type `end` to turn it off.

## Phase 3 Scale Modules
- **`guava/repo_graph.py` (`RepoGraph`)**: Cross-file symbol reference graph ranked with **Personalized PageRank** to fit the most relevant elided files into a strict token budget.
- **`guava/router.py` (`ComplexityRouter`, `LazyToolRegistry`)**: Routes simple queries to fast/local tiers and replaces upfront tool-schema bloat with keyword-searched lazy tool loading.

## Phase 4 Animated Guava Mascot (`extension/`)
The Chrome extension pill renders animated PNG sprites (`extension/sprites/`) that react live to your prompt size:
- **Dramatic Token Alerts:** **Confused (`Whoa, Big Prompt!`, 80+ tok)**, **Sad (`Heavy Prompt!`, 200+ tok)**, and **Angry (`Huge! Tokens Low!`, 400+ tok)**.
- **Happy Dance (`Optimize`):** Triggers **`Yay! Saved!`** alternating `saved.png` and `dance.png` when tokens are reduced.
- **`Reply` Modes:** `Lite` (<60 words, bullets), `Full` (balanced proper reply), `Ultra` (detailed deep dive).

### Token Prediction & Calculation Logic
1. **Input Token Count:** Splits the draft into word, punctuation, and newline chunks (`[A-Za-z0-9_]+|[^\s\w]|\n`) and applies a `1.1×` BPE subword multiplier (in Python, `TokenProfiler` uses `tiktoken` `cl100k_base` when installed, or `_SUBWORD_PATTERN`).
2. **Predicted Total Tokens (`~est`):** Before you hit Send, Guava estimates total turn usage as `draftTokens + max(20, draftTokens × replyMultiplier)` using `0.4×` (`Lite`), `1.2×` (`Full`), `2.5×` (`Ultra`), or `1.5×` (`OFF`).
3. **Actual Saved Tokens:** Computed deterministically as `beforeTokens - afterTokens` when you click **`Optimize`**.

See [INTERVIEW_GUIDE.md](INTERVIEW_GUIDE.md) for a deep dive into every algorithm and design trade-off.
