"""
Given a file and its changed line ranges (from diff_parser), figure out
WHICH functions/classes actually changed - as opposed to the whole file.

Why this matters (interview point): diff granularity is per-file by default.
A 2000-line file with one changed line would otherwise force us to treat
the entire file as "changed", which cascades into over-broad test
selection. Going down to the function/class level is what makes the
impact analysis precise instead of just "which files did you touch".
"""

from __future__ import annotations

import ast
from dataclasses import dataclass


@dataclass
class ChangedSymbol:
    name: str
    kind: str  # "function" | "async function" | "class"
    lineno: int
    end_lineno: int


def _ranges_overlap(a_start: int, a_end: int, b_start: int, b_end: int) -> bool:
    return a_start <= b_end and b_start <= a_end


class ASTAnalyzer:
    def find_changed_symbols(
        self, filepath: str, changed_line_ranges: list[tuple[int, int]]
    ) -> list[ChangedSymbol]:
        with open(filepath, "r", encoding="utf-8") as f:
            source = f.read()

        try:
            tree = ast.parse(source, filename=filepath)
        except SyntaxError:
            # A file that doesn't parse can't be analyzed at symbol level.
            # Fail safe: caller should treat the whole file as changed
            # rather than silently reporting "nothing changed".
            return []

        changed: list[ChangedSymbol] = []

        # Walk top-level AND nested defs (methods inside classes, functions
        # inside functions) - ast.walk() covers the whole tree, not just
        # module-level statements.
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                node_end = node.end_lineno if node.end_lineno is not None else node.lineno
                for start, end in changed_line_ranges:
                    if _ranges_overlap(node.lineno, node_end, start, end):
                        kind = (
                            "class"
                            if isinstance(node, ast.ClassDef)
                            else "async function"
                            if isinstance(node, ast.AsyncFunctionDef)
                            else "function"
                        )
                        changed.append(
                            ChangedSymbol(
                                name=node.name,
                                kind=kind,
                                lineno=node.lineno,
                                end_lineno=node_end,
                            )
                        )
                        break  # one match is enough; don't double-count a node
        return changed
