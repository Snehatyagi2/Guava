# Guava Interview Guide (40–50 LPA Prep)

Use this guide to explain **why** Guava is built the way it is and **how** each module works under the hood.

---

### 1. Why Do Tokens Explode in AI Tools? (`guava/profiler.py`)
- **Stateless $O(N^2)$ Replay:** LLMs have no built-in memory. Every turn re-sends the system prompt + all prior turns. Turn $k$ pays for turns $1 \dots k-1$ again, so total tokens scale quadratically: $\sum_{i=1}^N i = \frac{N(N+1)}{2}$.
- **4-Bucket Cost Model:** `TokenBreakdown` tracks `input`, `cached_input` (50%–90% cheaper), `output` (3×–5× costlier than input), and `reasoning` tokens.
- **Tokenization:** `TokenProfiler` uses `tiktoken` (`cl100k_base`) when installed and falls back to a subword regex splitter (`_SUBWORD_PATTERN`) that separates `camelCase`, punctuation, and digits—far more accurate than `len(text) / 4`.

### 2. How AST Slicing Saves 60–90% on Code Context (`guava/ast_slicer.py`)
- **Problem:** Dumping a 500-line file wastes thousands of tokens on unrelated functions.
- **Solution:** `ASTSlicer` parses Python into an **Abstract Syntax Tree (AST)** (supporting `tree-sitter-python` or stdlib `ast`).
  - `elide_source()` builds an Aider-style **Repo Map**: keeps imports, class names, and function signatures/types, replacing function bodies with `...`.
  - `slice_symbols()` performs a **BFS dependency walk** (`_find_called_names`) from the target function so direct local helper functions and imports are included automatically while unrelated code is excluded.

### 3. How 3-Tier Hybrid Memory Works (`guava/memory.py`)
Instead of naive truncation (amnesia) or vague prose summaries (hallucinations):
1. **Working Memory:** Keeps only the last `K` turns verbatim for immediate pronouns/context.
2. **Core State (`CoreState`):** A bounded, in-place JSON object (`goal`, `decisions`, `active_symbols`, `constraints`, `open_tasks`) that stays $O(1)$ in size and preserves exact symbol names.
3. **Archival Memory (SQLite + BM25):** Older turns spill into SQLite. On a new query, `recall_archival()` scores archived turns using **BM25** (TF-IDF with length normalization: $k_1=1.5, b=0.75$) and injects only top-$K$ relevant snippets.
4. **Session Handoff:** `export_handoff()` outputs a compact `[GUAVA_HANDOFF]` block so users can reset a long web chat without losing state.

### 4. Deterministic Compression & Prefix Caching (`guava/compressor.py`)
- **Why deterministic first?** Calling a second LLM to compress every prompt adds latency and cost. `minify_prompt()` strips polite filler and whitespace while preserving fenced code blocks (` ```...``` `) untouched.
- **Log Trimming (`trim_logs`):** Strips ANSI escape codes, collapses consecutive duplicate lines, and retains error/traceback lines plus the tail.
- **Prefix Cache Alignment (`build_cache_aligned_prompt`):** Provider prompt caches match from the **start** of the payload. Putting static instructions + tool definitions first and dynamic memory/code slices last prevents cache invalidation.
