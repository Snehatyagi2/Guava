# Guava v2.0 — Recruiter Audit, Discrepancy Fixes & Enterprise Roadmap

This document captures an engineering audit of **Guava v1.x** from two lenses:
1. **Strict Technical Recruiter / Hiring Bar (40–50 LPA):** Where the current codebase or `README.md` has inconsistencies, unused hooks, or prototype shortcuts.
2. **Principal / Pro Developer:** Exact fixes and the **v2.0** architecture needed to elevate Guava into a company-grade LLM optimization platform.

---

## Part 1: Discrepancies & Gaps Found in Current Repo

| # | Area | Recruiter / Reviewer Observation | Pro-Developer Fix |
| :--- | :--- | :--- | :--- |
| 1 | **`README.md` vs. Live Benchmark** | `README.md` lists `91,371 → 23,886` tokens (`72.3%` on Case 10), whereas running `python -m guava.cli benchmark --cases 10` today outputs **`91,802 → 23,933` (`70.5%` on Case 10)** because `guava/` grew. | Add a `--update-readme` flag or CI check that auto-syncs `README.md` benchmark tables from `run_10_case_comparison()` so docs never drift. |
| 2 | **Unused `_ts_parser` in `ast_slicer.py`** | `ASTSlicer` initializes `self._ts_parser` (`tree-sitter-python`), but `elide_source()` and `slice_symbols()` only call Python's `stdlib ast`. | Implement a clean `ParserBackend` strategy interface: route `.py` to `stdlib ast` (or `tree-sitter-python`) and `.ts/.js/.go/.java` to `tree-sitter` grammars. |
| 3 | **Unbounded File Path Access in `mcp_server.py`** | `guava_slice_file` and `guava_repo_map` read any `file_path` / `directory` passed in JSON-RPC args without workspace sandboxing. | Enforce a `workspace_root` boundary (`Path.resolve().is_relative_to(workspace_root)`) and reject path-traversal attempts with JSON-RPC `-32602`. |
| 4 | **No CI/CD Pipeline** | Tests (`unittest` + `node tests/test_extension.mjs`) run manually; no automated PR/push gate exists. | Add `.github/workflows/ci.yml` running Python tests, JS DOM tests, and a benchmark regression gate (`total_reduction_pct >= 65%`). |
| 5 | **Heuristic-Only Token Counts in `.venv`** | `tiktoken` is optional and not installed in `.venv`, so `TokenProfiler` defaults to `heuristic-bpe`; live API `usage` logs aren't benchmarked yet. | Add an optional `LiveAPIBenchmark` runner (OpenAI/Anthropic/Gemini `usage` fields) to publish exact `tiktoken` + real server-side token deltas. |
| 6 | **Chrome Extension Disconnected from Python Engine** | The MV3 extension uses JS regex minification (`REWRITE_RULES`) and cannot run `ASTSlicer` or `HybridMemoryManager` in the browser. | Add an optional localhost bridge (`http://127.0.0.1:8765`) so when the local Guava server is running, the extension upgrades seamlessly from regex to full Python engine compression. |

---

## Part 2: Guava v2.0 — Company-Grade Product Architecture

To evolve Guava from a developer toolkit into an **enterprise AI infrastructure product**:

1. **OpenAI-Compatible Reverse-Proxy Gateway (`guava/gateway.py`):**
   * Async **FastAPI + httpx** proxy (`/v1/chat/completions`, `/v1/messages`) sitting between any app/IDE and upstream providers (OpenAI, Anthropic, Gemini, vLLM).
   * Automatically applies `HybridMemoryManager`, `ContextCompressor`, `ComplexityRouter`, and `LazyToolRegistry` on every request transparently.
2. **Semantic Cache Layer (`guava/semantic_cache.py`):**
   * Inspired by **GPTCache**: embed incoming prompts with a fast local encoder (`all-MiniLM-L6-v2` / ONNX) and query Redis/SQLite vector index (`cosine >= 0.92`, namespaced by `model + system_prompt_hash`) to serve repeat intents in `<15ms` at zero LLM cost.
3. **Multi-Language Tree-sitter Slicing (`guava/ast_slicer.py`):**
   * Add `.scm` tag queries for **TypeScript/JavaScript, Go, Java, and Rust** so `RepoGraph` (Personalized PageRank) works on polyglot microservices, not just Python.
4. **OpenTelemetry GenAI Observability (`guava/telemetry.py`):**
   * Emit standard `gen_ai.usage.prompt_tokens`, `gen_ai.usage.completion_tokens`, `guava.tokens.saved`, `guava.cache.hit_rate`, and `p95` gateway overhead (`<25ms` target) to any OTel collector / Grafana dashboard.
5. **Optional `LLMLingua-2` ONNX Plugin (`guava/compressor.py`):**
   * Add a pluggable local BERT token-classifier stage for compressing massive unstructured RAG documents (2×–10×) while keeping deterministic rules as the zero-latency default.
6. **Hardened Security & Verification (`Code Red` Ready):**
   * Workspace path sandboxing in `GuavaMCPServer`, ReDoS-safe regexes, SQLite parameterized queries, and CI latency/accuracy gates.
