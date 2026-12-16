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

## Benchmark Results (Verified)

Measured by `python -m guava.cli benchmark` (`heuristic-bpe` backend; supports `tiktoken` & `tree-sitter` via optional extras):

| Optimization Layer | Baseline Tokens | Guava Tokens | Reduction |
| :--- | ---: | ---: | ---: |
| AST Symbol Slicing (`billing.py`) | 690 | 245 | **64.5%** |
| Terminal Log Trimming | 758 | 138 | **81.8%** |
| 15-Turn Hybrid Memory | 37,200 | 13,489 | **63.7%** |
| **Total Session** | **38,648** | **13,872** | **64.1%** |

Estimated API cost (`claude-sonnet` preset): `$0.1159` → `$0.0266`.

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

## Toggleable Skill & Live MCP Server (`guava` / `end`)
Copy `rules/guava-trigger.md` and `skill/guava/SKILL.md` into your AI coding tool's rules/skills directory:
- Type **`guava`** to enable Token-Saver Mode (terse answers, diff-only edits, targeted reads).
- Type **`end`** to restore full, detailed explanations.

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

See [INTERVIEW_GUIDE.md](INTERVIEW_GUIDE.md) for a deep dive into every algorithm and design trade-off.
