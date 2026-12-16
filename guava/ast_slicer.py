"""AST-based code slicer and elided repo-map generator (Aider-style)."""

from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from guava.profiler import TokenProfiler

try:  # Optional Tree-sitter acceleration
    import tree_sitter  # type: ignore
    import tree_sitter_python  # type: ignore
except ImportError:  # pragma: no cover - optional dependency
    tree_sitter = None
    tree_sitter_python = None


@dataclass(frozen=True)
class SliceResult:
    """Result of slicing a source file to only relevant symbols and imports."""

    file_path: str
    content: str
    symbols_included: list[str]
    baseline_tokens: int
    sliced_tokens: int
    reduction_pct: float


class ASTSlicer:
    """Parses Python source into ASTs to produce elided repo maps and symbol slices."""

    def __init__(self, profiler: TokenProfiler | None = None) -> None:
        self.profiler = profiler or TokenProfiler()
        self._ts_parser = self._init_treesitter()

    @staticmethod
    def _init_treesitter():
        if tree_sitter is None or tree_sitter_python is None:
            return None
        try:
            lang = tree_sitter.Language(tree_sitter_python.language())
            return tree_sitter.Parser(lang)
        except Exception:
            return None

    @property
    def parser_backend(self) -> str:
        return "tree-sitter-python" if self._ts_parser is not None else "stdlib-ast"

    def elide_source(self, source: str, file_path: str = "<memory>") -> str:
        """Return an elided view (imports, classes, signatures only; bodies replaced with '...')."""
        tree = ast.parse(source)
        lines = source.splitlines()
        out: list[str] = [f"# File: {file_path}"]

        for node in tree.body:
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                out.append(self._slice_lines(lines, node.lineno, node.end_lineno or node.lineno))
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                out.append(self._format_func_signature(node, indent=""))
            elif isinstance(node, ast.ClassDef):
                out.append(self._format_class_elided(node))

        return "\n".join(out)

    def slice_symbols(
        self,
        source: str,
        target_symbols: Iterable[str],
        file_path: str = "<memory>",
        include_referenced_helpers: bool = True,
    ) -> SliceResult:
        """Extract only target symbols, their imports, and direct local helper dependencies."""
        targets = set(target_symbols)
        tree = ast.parse(source)
        lines = source.splitlines()

        top_defs: dict[str, ast.AST] = {}
        imports: list[str] = []
        for node in tree.body:
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                imports.append(self._slice_lines(lines, node.lineno, node.end_lineno or node.lineno))
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                top_defs[node.name] = node

        selected: list[str] = []
        queue = [name for name in targets if name in top_defs]
        seen: set[str] = set()

        while queue:
            name = queue.pop(0)
            if name in seen:
                continue
            seen.add(name)
            selected.append(name)
            if include_referenced_helpers:
                for ref in self._find_called_names(top_defs[name]):
                    if ref in top_defs and ref not in seen:
                        queue.append(ref)

        chunks: list[str] = [f"# Slice: {file_path} (symbols: {', '.join(selected) or 'none'})"]
        if imports:
            chunks.append("\n".join(imports))

        for name in top_defs:
            if name in seen:
                node = top_defs[name]
                start = min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])])
                end = getattr(node, "end_lineno", node.lineno) or node.lineno
                chunks.append(f"# L{start}-L{end}\n" + self._slice_lines(lines, start, end))

        sliced_text = "\n\n".join(chunks)
        base_tok = self.profiler.count_tokens(source)
        slice_tok = self.profiler.count_tokens(sliced_text)
        pct = ((base_tok - slice_tok) / base_tok * 100.0) if base_tok > 0 else 0.0

        return SliceResult(
            file_path=file_path,
            content=sliced_text,
            symbols_included=selected,
            baseline_tokens=base_tok,
            sliced_tokens=slice_tok,
            reduction_pct=round(max(0.0, pct), 2),
        )

    def build_repo_map(self, root_dir: str | Path, max_files: int = 30) -> str:
        """Build a compact elided repo map across Python files in a directory."""
        root = Path(root_dir)
        files = sorted(
            p for p in root.rglob("*.py")
            if ".venv" not in p.parts and "__pycache__" not in p.parts
        )[:max_files]
        sections: list[str] = []
        for path in files:
            try:
                src = path.read_text(encoding="utf-8")
                rel = path.relative_to(root).as_posix()
                sections.append(self.elide_source(src, file_path=rel))
            except (OSError, SyntaxError):
                continue
        return "\n\n".join(sections)

    @staticmethod
    def _slice_lines(lines: list[str], start: int, end: int) -> str:
        return "\n".join(lines[start - 1 : end])

    @staticmethod
    def _find_called_names(node: ast.AST) -> set[str]:
        names: set[str] = set()
        for child in ast.walk(node):
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name):
                names.add(child.func.id)
            elif isinstance(child, ast.Name):
                names.add(child.id)
        return names

    @staticmethod
    def _format_func_signature(node: ast.FunctionDef | ast.AsyncFunctionDef, indent: str) -> str:
        prefix = "async def " if isinstance(node, ast.AsyncFunctionDef) else "def "
        args = ast.unparse(node.args)
        ret = f" -> {ast.unparse(node.returns)}" if node.returns else ""
        return f"{indent}{prefix}{node.name}({args}){ret}: ..."

    def _format_class_elided(self, node: ast.ClassDef) -> str:
        bases = f"({', '.join(ast.unparse(b) for b in node.bases)})" if node.bases else ""
        lines = [f"class {node.name}{bases}:"]
        methods = [
            n for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]
        if not methods:
            lines.append("    ...")
        else:
            for m in methods:
                lines.append(self._format_func_signature(m, indent="    "))
        return "\n".join(lines)
