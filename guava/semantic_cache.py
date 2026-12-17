"""Model-isolated SQLite semantic & exact-match cache (GPTCache-inspired, zero external deps)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import re
import sqlite3
import time

_TOKEN_RE = re.compile(r"[a-z0-9_]+")


@dataclass(frozen=True)
class CacheHit:
    """Result returned on a semantic or exact cache hit."""

    response: str
    similarity: float
    match_type: str  # "exact" or "semantic"


class SemanticCache:
    """Caches LLM responses by (model, system_hash) using exact SHA-256 + cosine TF similarity."""

    def __init__(
        self,
        db_path: str | Path = ":memory:",
        similarity_threshold: float = 0.88,
        ttl_seconds: int = 3600,
    ) -> None:
        self.similarity_threshold = similarity_threshold
        self.ttl_seconds = ttl_seconds
        self._conn = sqlite3.connect(str(db_path))
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS semantic_cache ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "namespace TEXT NOT NULL, "
            "prompt_hash TEXT NOT NULL, "
            "prompt_text TEXT NOT NULL, "
            "tf_json TEXT NOT NULL, "
            "response TEXT NOT NULL, "
            "created_at REAL NOT NULL)"
        )
        self._conn.commit()

    @staticmethod
    def _namespace(model: str, system_prompt: str) -> str:
        sys_hash = hashlib.sha256(system_prompt.encode("utf-8")).hexdigest()[:16]
        return f"{model}:{sys_hash}"

    @staticmethod
    def _prompt_hash(prompt: str) -> str:
        return hashlib.sha256(prompt.strip().encode("utf-8")).hexdigest()

    @staticmethod
    def _tf_vector(text: str) -> dict[str, int]:
        return dict(Counter(_TOKEN_RE.findall(text.lower())))

    @staticmethod
    def _cosine(a: dict[str, int], b: dict[str, int]) -> float:
        if not a or not b:
            return 0.0
        dot = sum(val * b.get(k, 0) for k, val in a.items())
        if dot == 0:
            return 0.0
        norm_a = math.sqrt(sum(v * v for v in a.values()))
        norm_b = math.sqrt(sum(v * v for v in b.values()))
        return dot / (norm_a * norm_b)

    def store(self, prompt: str, response: str, *, model: str = "default", system_prompt: str = "") -> None:
        ns = self._namespace(model, system_prompt)
        p_hash = self._prompt_hash(prompt)
        tf_json = json.dumps(self._tf_vector(prompt), separators=(",", ":"))
        self._conn.execute(
            "INSERT INTO semantic_cache (namespace, prompt_hash, prompt_text, tf_json, response, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (ns, p_hash, prompt, tf_json, response, time.time()),
        )
        self._conn.commit()

    def lookup(self, prompt: str, *, model: str = "default", system_prompt: str = "") -> CacheHit | None:
        ns = self._namespace(model, system_prompt)
        p_hash = self._prompt_hash(prompt)
        cutoff = time.time() - self.ttl_seconds

        exact = self._conn.execute(
            "SELECT response FROM semantic_cache WHERE namespace = ? AND prompt_hash = ? AND created_at >= ? "
            "ORDER BY id DESC LIMIT 1",
            (ns, p_hash, cutoff),
        ).fetchone()
        if exact:
            return CacheHit(response=exact[0], similarity=1.0, match_type="exact")

        rows = self._conn.execute(
            "SELECT tf_json, response FROM semantic_cache WHERE namespace = ? AND created_at >= ?",
            (ns, cutoff),
        ).fetchall()
        if not rows:
            return None

        q_vec = self._tf_vector(prompt)
        best_sim = 0.0
        best_resp = ""
        for tf_raw, resp in rows:
            sim = self._cosine(q_vec, json.loads(tf_raw))
            if sim > best_sim:
                best_sim = sim
                best_resp = resp

        if best_sim >= self.similarity_threshold:
            return CacheHit(response=best_resp, similarity=round(best_sim, 4), match_type="semantic")
        return None

    def close(self) -> None:
        self._conn.close()
