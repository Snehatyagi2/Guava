"""Complexity-based model router (RouteLLM/FrugalGPT) and lazy tool registry (defer_loading)."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any

_REASONING_RE = re.compile(
    r"\b(?:architect|refactor|debug|race condition|deadlock|security|optimize|algorithm|migrate|distributed)\b",
    re.I,
)
_SIMPLE_RE = re.compile(
    r"\b(?:summarize|format|rename|typo|translate|explain briefly|convert json|list)\b",
    re.I,
)
_TOKEN_RE = re.compile(r"[a-z0-9_]+")


@dataclass(frozen=True)
class RouteDecision:
    """Routing recommendation for a prompt."""

    tier: str  # "fast", "standard", or "frontier"
    complexity_score: float
    reason: str


class ComplexityRouter:
    """Routes low-complexity prompts to fast/local models and reserves frontier models for hard tasks."""

    @staticmethod
    def route(prompt: str, code_tokens: int = 0) -> RouteDecision:
        score = 0.2
        reasons: list[str] = []

        if code_tokens > 800:
            score += 0.35
            reasons.append("large code context")
        elif code_tokens > 200:
            score += 0.15
            reasons.append("moderate code context")

        reasoning_hits = len(_REASONING_RE.findall(prompt))
        if reasoning_hits:
            score += min(0.45, 0.2 * reasoning_hits)
            reasons.append("complex reasoning keywords")

        if _SIMPLE_RE.search(prompt) and reasoning_hits == 0:
            score -= 0.15
            reasons.append("simple transformation/summary intent")

        score = round(max(0.0, min(1.0, score)), 2)
        if score < 0.35:
            tier = "fast"
        elif score < 0.70:
            tier = "standard"
        else:
            tier = "frontier"

        return RouteDecision(
            tier=tier,
            complexity_score=score,
            reason=", ".join(reasons) or "baseline query complexity",
        )


class LazyToolRegistry:
    """Eliminates the 'Tool Tax' by storing schemas off-prompt and returning only top-K matches."""

    META_TOOL_SCHEMA: dict[str, Any] = {
        "name": "search_tools",
        "description": "Search available tools by keyword and load only matching schemas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "top_k": {"type": "integer", "default": 3},
            },
            "required": ["query"],
        },
    }

    def __init__(self) -> None:
        self._tools: dict[str, dict[str, Any]] = {}

    def register(self, schema: dict[str, Any]) -> None:
        name = schema["name"]
        self._tools[name] = schema

    def search(self, query: str, top_k: int = 3) -> list[dict[str, Any]]:
        q_terms = set(_TOKEN_RE.findall(query.lower()))
        if not q_terms:
            return []
        scored: list[tuple[int, dict[str, Any]]] = []
        for schema in self._tools.values():
            haystack = f"{schema.get('name', '')} {schema.get('description', '')}".lower()
            h_terms = set(_TOKEN_RE.findall(haystack))
            overlap = len(q_terms & h_terms)
            if overlap > 0:
                scored.append((overlap, schema))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [s for _, s in scored[:top_k]]
