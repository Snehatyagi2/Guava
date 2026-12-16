"""Cross-file symbol dependency graph and Personalized PageRank context selector (Aider-style)."""

from __future__ import annotations

import ast
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from guava.ast_slicer import ASTSlicer
from guava.profiler import TokenProfiler


@dataclass(frozen=True)
class RankedFile:
    """A repository file ranked by Personalized PageRank relevance."""

    rel_path: str
    score: float
    elided_view: str
    tokens: int


class RepoGraph:
    """Builds a cross-file symbol reference graph and ranks files with Personalized PageRank."""

    def __init__(self, profiler: TokenProfiler | None = None) -> None:
        self.profiler = profiler or TokenProfiler()
        self.slicer = ASTSlicer(profiler=self.profiler)

    def rank_files(
        self,
        root_dir: str | Path,
        seed_files: list[str] | None = None,
        *,
        damping: float = 0.85,
        iterations: int = 25,
        max_files: int = 40,
    ) -> list[RankedFile]:
        """Rank Python files in root_dir using Personalized PageRank seeded by active files."""
        root = Path(root_dir)
        py_files = sorted(
            p for p in root.rglob("*.py")
            if ".venv" not in p.parts and "__pycache__" not in p.parts
        )[:max_files]
        if not py_files:
            return []

        defs_by_symbol: dict[str, set[str]] = defaultdict(set)
        refs_by_file: dict[str, set[str]] = {}
        elided_by_file: dict[str, str] = {}

        for path in py_files:
            rel = path.relative_to(root).as_posix()
            try:
                src = path.read_text(encoding="utf-8")
                tree = ast.parse(src)
            except (OSError, SyntaxError):
                continue

            elided_by_file[rel] = self.slicer.elide_source(src, file_path=rel)
            refs: set[str] = set()
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    defs_by_symbol[node.name].add(rel)
                elif isinstance(node, ast.Name):
                    refs.add(node.id)
                elif isinstance(node, ast.Attribute):
                    refs.add(node.attr)
            refs_by_file[rel] = refs

        nodes = sorted(elided_by_file.keys())
        if not nodes:
            return []

        # Build directed edges: file A -> file B if A references a symbol defined in B
        edges: dict[str, list[str]] = {n: [] for n in nodes}
        for src_file, refs in refs_by_file.items():
            targets: set[str] = set()
            for sym in refs:
                for def_file in defs_by_symbol.get(sym, ()):
                    if def_file != src_file:
                        targets.add(def_file)
            edges[src_file] = sorted(targets)

        seeds = set(seed_files or []) & set(nodes)
        personalization = {
            n: (1.0 / len(seeds) if n in seeds else 0.0) if seeds else (1.0 / len(nodes))
            for n in nodes
        }
        ranks = dict(personalization)

        for _ in range(iterations):
            next_ranks = {n: (1.0 - damping) * personalization[n] for n in nodes}
            dangling_mass = sum(ranks[n] for n in nodes if not edges[n])
            for n in nodes:
                next_ranks[n] += damping * dangling_mass * personalization[n]
                if edges[n]:
                    share = damping * ranks[n] / len(edges[n])
                    for dst in edges[n]:
                        next_ranks[dst] += share
            ranks = next_ranks

        ranked = [
            RankedFile(
                rel_path=n,
                score=round(ranks[n], 6),
                elided_view=elided_by_file[n],
                tokens=self.profiler.count_tokens(elided_by_file[n]),
            )
            for n in nodes
        ]
        ranked.sort(key=lambda r: r.score, reverse=True)
        return ranked

    def build_budgeted_map(
        self,
        root_dir: str | Path,
        seed_files: list[str] | None = None,
        max_tokens: int = 1200,
    ) -> str:
        """Return the highest-ranked elided file views that fit within max_tokens."""
        ranked = self.rank_files(root_dir, seed_files=seed_files)
        selected: list[str] = []
        used = 0
        for item in ranked:
            if used + item.tokens > max_tokens and selected:
                break
            selected.append(item.elided_view)
            used += item.tokens
        return "\n\n".join(selected)
