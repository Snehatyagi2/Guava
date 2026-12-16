"""3-Tier Hybrid Memory Engine: Working Window + Incremental JSON Core + SQLite BM25 Recall."""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass, field
import json
import math
from pathlib import Path
import re
import sqlite3
from typing import Any

from guava.profiler import TokenProfiler

_WORD_RE = re.compile(r"[A-Za-z0-9_./:-]+")


@dataclass
class CoreState:
    """Fixed-size structured state (gist) that updates in-place instead of growing O(N^2)."""

    goal: str = ""
    decisions: list[str] = field(default_factory=list)
    active_symbols: list[str] = field(default_factory=list)
    constraints: list[str] = field(default_factory=list)
    open_tasks: list[str] = field(default_factory=list)

    def update(
        self,
        *,
        goal: str | None = None,
        decision: str | None = None,
        symbols: list[str] | None = None,
        constraint: str | None = None,
        open_task: str | None = None,
        max_items: int = 5,
    ) -> None:
        if goal is not None:
            self.goal = goal.strip()
        if decision:
            self._append_bounded(self.decisions, decision.strip(), max_items)
        if symbols:
            for sym in symbols:
                self._append_bounded(self.active_symbols, sym.strip(), max_items * 2)
        if constraint:
            self._append_bounded(self.constraints, constraint.strip(), max_items)
        if open_task:
            self._append_bounded(self.open_tasks, open_task.strip(), max_items)

    @staticmethod
    def _append_bounded(target: list[str], item: str, limit: int) -> None:
        if item and item not in target:
            target.append(item)
            if len(target) > limit:
                del target[0]

    def to_compact_json(self) -> str:
        payload = {k: v for k, v in asdict(self).items() if v}
        return json.dumps(payload, separators=(",", ":"))


class HybridMemoryManager:
    """Replaces unbounded chat replay with Working Memory + Core State + SQLite BM25 Archive."""

    def __init__(
        self,
        db_path: str | Path = ":memory:",
        working_window_size: int = 2,
        profiler: TokenProfiler | None = None,
    ) -> None:
        self.working_window_size = max(1, working_window_size)
        self.profiler = profiler or TokenProfiler()
        self.core_state = CoreState()
        self._working: list[tuple[str, str]] = []
        self._conn = sqlite3.connect(str(db_path))
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS turns ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "user_msg TEXT NOT NULL, "
            "assistant_msg TEXT NOT NULL)"
        )
        self._conn.commit()

    def add_turn(self, user_msg: str, assistant_msg: str) -> None:
        """Record a turn in working memory and spill older turns to SQLite archival storage."""
        self._working.append((user_msg, assistant_msg))
        if len(self._working) > self.working_window_size:
            old_u, old_a = self._working.pop(0)
            self._conn.execute(
                "INSERT INTO turns (user_msg, assistant_msg) VALUES (?, ?)",
                (old_u, old_a),
            )
            self._conn.commit()

    def recall_archival(self, query: str, top_k: int = 2) -> list[dict[str, Any]]:
        """Retrieve only relevant archived turns using pure-Python BM25 keyword scoring."""
        rows = self._conn.execute("SELECT id, user_msg, assistant_msg FROM turns").fetchall()
        if not rows:
            return []

        docs = [self._tokenize(f"{u} {a}") for _, u, a in rows]
        query_terms = self._tokenize(query)
        if not query_terms:
            return []

        n_docs = len(docs)
        avg_dl = sum(len(d) for d in docs) / n_docs
        df: Counter[str] = Counter()
        for d in docs:
            for term in set(d):
                df[term] += 1

        k1, b = 1.5, 0.75
        scored: list[tuple[float, int, str, str]] = []
        for (turn_id, u, a), doc_tokens in zip(rows, docs):
            tf = Counter(doc_tokens)
            dl = len(doc_tokens) or 1
            score = 0.0
            for term in query_terms:
                if tf[term] == 0:
                    continue
                idf = math.log((n_docs - df[term] + 0.5) / (df[term] + 0.5) + 1.0)
                num = tf[term] * (k1 + 1.0)
                den = tf[term] + k1 * (1.0 - b + b * (dl / avg_dl))
                score += idf * (num / den)
            if score > 0:
                scored.append((score, turn_id, u, a))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [
            {"id": tid, "score": round(s, 3), "user": u, "assistant": a}
            for s, tid, u, a in scored[:top_k]
        ]

    def build_context(self, query: str, top_k_recall: int = 2) -> str:
        """Assemble the O(1)-bounded memory context for the next LLM turn."""
        sections: list[str] = []
        core_json = self.core_state.to_compact_json()
        if core_json != "{}":
            sections.append(f"[CORE_STATE]\n{core_json}")

        recalled = self.recall_archival(query, top_k=top_k_recall)
        if recalled:
            snippets = [
                f"- (turn #{r['id']}) U: {r['user'][:140]} | A: {r['assistant'][:160]}"
                for r in recalled
            ]
            sections.append("[ARCHIVAL_RECALL]\n" + "\n".join(snippets))

        if self._working:
            recent = [f"U: {u}\nA: {a}" for u, a in self._working]
            sections.append("[WORKING_MEMORY]\n" + "\n---\n".join(recent))

        return "\n\n".join(sections)

    def export_handoff(self) -> str:
        """Export a compact session-handoff block for starting a fresh chat without losing state."""
        last_turn = ""
        if self._working:
            u, a = self._working[-1]
            last_turn = f"\nlast_user: {u[:160]}\nlast_assistant: {a[:200]}"
        return f"[GUAVA_HANDOFF]\nstate={self.core_state.to_compact_json()}{last_turn}"

    def close(self) -> None:
        self._conn.close()

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        return [t.lower() for t in _WORD_RE.findall(text) if len(t) > 1]
