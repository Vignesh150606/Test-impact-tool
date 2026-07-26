"""
Builds a directed graph over the WHOLE repo: edge (A -> B) means "file A
imports file B", built once by statically parsing every .py file's import
statements.

Spec note / deliberate generalization: the original spec describes this as
a graph of "test_file -> module" edges. But Day 2's transitive closure
("if module A imports module B, and B changed, then anything importing A
is also potentially affected") only works if we also have edges BETWEEN
app modules, not just from test files. So this graph includes edges from
every file, app code and tests alike - test files are just some of the
nodes. Worth calling this out explicitly: it's the difference between
implementing the letter of a spec vs. the intent behind it.
"""

from __future__ import annotations

import ast
import os

import networkx as nx

_SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", "venv", ".venv", "node_modules"}


class GraphBuilder:
    def __init__(self, repo_root: str):
        self.repo_root = os.path.abspath(repo_root)
        # dotted module path <-> file path (relative to repo root), e.g.
        # "app.math_utils" <-> "app/math_utils.py"
        self._module_to_file: dict[str, str] = {}
        self._file_to_module: dict[str, str] = {}

    def _discover_python_files(self) -> list[str]:
        py_files = []
        for dirpath, dirnames, filenames in os.walk(self.repo_root):
            dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
            for fname in filenames:
                if fname.endswith(".py"):
                    full = os.path.join(dirpath, fname)
                    rel = os.path.relpath(full, self.repo_root).replace(os.sep, "/")
                    py_files.append(rel)
        return py_files

    def _build_module_index(self, py_files: list[str]) -> None:
        for rel_path in py_files:
            if rel_path.endswith("/__init__.py"):
                dotted = rel_path[: -len("/__init__.py")].replace("/", ".")
            elif rel_path == "__init__.py":
                dotted = ""  # repo-root package init, rarely used
            else:
                dotted = rel_path[: -len(".py")].replace("/", ".")
            self._module_to_file[dotted] = rel_path
            self._file_to_module[rel_path] = dotted

    def _resolve_absolute(self, dotted: str) -> str | None:
        """dotted like 'app.math_utils' -> 'app/math_utils.py', if internal."""
        if dotted in self._module_to_file:
            return self._module_to_file[dotted]
        # 'from app import service' imports a *submodule* named service -
        # dotted here would be just 'app', and 'service' is one of the
        # imported names, so callers check dotted + '.' + name separately.
        return None

    def _resolve_relative(self, current_module: str, level: int, module: str | None) -> str:
        """
        Resolve a relative import ('from . import x', 'from ..pkg import y')
        to a dotted absolute path, based on the importing file's own
        package location. `level` is the number of leading dots.
        """
        parts = current_module.split(".")
        # level=1 ('from . import x') means "my own package" -> drop just
        # the current module's own name (last part), keep the package.
        base_parts = parts[: -level] if level <= len(parts) else []
        if module:
            base_parts = base_parts + module.split(".")
        return ".".join(base_parts)

    def build(self) -> nx.DiGraph:
        graph = nx.DiGraph()
        py_files = self._discover_python_files()
        self._build_module_index(py_files)

        for rel_path in py_files:
            graph.add_node(rel_path)

        for rel_path in py_files:
            full_path = os.path.join(self.repo_root, rel_path)
            current_module = self._file_to_module[rel_path]
            try:
                with open(full_path, "r", encoding="utf-8") as f:
                    tree = ast.parse(f.read(), filename=full_path)
            except SyntaxError:
                continue  # can't statically analyze an unparseable file

            for node in ast.walk(tree):
                targets: list[str] = []

                if isinstance(node, ast.Import):
                    # e.g. "import app.math_utils" or "import os"
                    for alias in node.names:
                        targets.append(alias.name)

                elif isinstance(node, ast.ImportFrom):
                    if node.level and node.level > 0:
                        # relative import: "from .math_utils import add"
                        # or "from .. import mod_a" (module=None, dots only)
                        resolved_base = self._resolve_relative(
                            current_module, node.level, node.module
                        )
                        targets.append(resolved_base)
                        # Same submodule caveat as the absolute case below:
                        # "from .. import mod_a" imports mod_a as a NAME,
                        # which might itself be a submodule of the
                        # resolved base package (e.g. pkg/mod_a.py), not
                        # just an attribute of pkg/__init__.py.
                        for alias in node.names:
                            targets.append(
                                f"{resolved_base}.{alias.name}" if resolved_base
                                else alias.name
                            )
                    elif node.module:
                        # absolute import: "from app.math_utils import add"
                        targets.append(node.module)
                        # ALSO consider "from app import service" - here
                        # node.module = "app", and each imported name might
                        # itself be a submodule (service.py inside app/).
                        for alias in node.names:
                            targets.append(f"{node.module}.{alias.name}")

                for dotted in targets:
                    resolved_file = self._resolve_absolute(dotted)
                    if resolved_file and resolved_file != rel_path:
                        graph.add_edge(rel_path, resolved_file)
                    # If it doesn't resolve, it's an external/stdlib import
                    # (e.g. "os", "pytest") - out of scope: we only track
                    # dependencies *within* the repo, since only internal
                    # changes can trigger internal test impact.

        return graph
