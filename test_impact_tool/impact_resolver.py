"""
Given the import graph and a set of changed files, find every test file
that could be affected - directly or transitively.

Direction reminder: graph edges are (importer -> imported), e.g.
service.py -> math_utils.py means "service.py imports math_utils.py".
If math_utils.py changed, we need everything that has a path TO
math_utils.py in this graph - i.e. its ancestors. That's exactly what
"BFS backward through the graph" means in the spec: we walk edges in
reverse (imported <- importer) starting from the changed file.

Design decision on depth capping (this deserves an explicit note, because
the spec contradicts itself here): step 2 says "cap BFS depth or you'll
over-include", but the Edge Cases section says a god-module pulling in
the whole repo "is correct behavior, not a bug." Those two statements are
in tension. We resolve it by defaulting to UNLIMITED depth - because
"bias toward safety, not speed" (step 3) is the philosophy we're told to
actually optimize for, and a depth cap silently breaks that guarantee for
anything imported deep in the dependency chain. We still expose
`max_depth` as an opt-in knob for teams that want to trade recall for
speed on a pathologically deep or god-module-heavy graph - but it's off
by default, and turning it on is a deliberate, visible trade-off rather
than a silent one.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

import networkx as nx


def is_test_file(path: str) -> bool:
    """Mirrors pytest's default collection patterns: test_*.py / *_test.py."""
    filename = path.rsplit("/", 1)[-1]
    return filename.startswith("test_") or filename.endswith("_test.py")


@dataclass
class FileImpact:
    changed_file: str
    changed_functions: list[str]
    affected_tests: list[str]
    has_no_coverage: bool  # True if changed file has zero affected tests


@dataclass
class ImpactReport:
    per_file: list[FileImpact] = field(default_factory=list)

    @property
    def all_affected_tests(self) -> list[str]:
        seen: set[str] = set()
        ordered: list[str] = []
        for fi in self.per_file:
            for t in fi.affected_tests:
                if t not in seen:
                    seen.add(t)
                    ordered.append(t)
        return ordered

    @property
    def uncovered_files(self) -> list[str]:
        return [fi.changed_file for fi in self.per_file if fi.has_no_coverage]


class ImpactResolver:
    def __init__(self, graph: nx.DiGraph, max_depth: int | None = None):
        self.graph = graph
        self.max_depth = max_depth

    def _ancestors_within_depth(self, node: str) -> set[str]:
        """
        BFS backward (against edge direction) from `node`, collecting every
        node that has a path TO `node`. Depth-limited only if max_depth is
        set; unbounded by default (see module docstring for why).
        """
        if node not in self.graph:
            return set()

        visited: set[str] = set()
        queue: deque[tuple[str, int]] = deque([(node, 0)])

        while queue:
            current, depth = queue.popleft()
            if self.max_depth is not None and depth >= self.max_depth:
                continue
            for predecessor in self.graph.predecessors(current):
                if predecessor not in visited:
                    visited.add(predecessor)
                    queue.append((predecessor, depth + 1))

        return visited

    def resolve_one(self, changed_file: str, changed_functions: list[str]) -> FileImpact:
        ancestors = self._ancestors_within_depth(changed_file)

        affected = {a for a in ancestors if is_test_file(a)}
        # If the changed file IS itself a test file, it must run too -
        # someone editing test_math_utils.py directly wants that test
        # executed even though nothing "imports" a test file.
        if is_test_file(changed_file):
            affected.add(changed_file)

        return FileImpact(
            changed_file=changed_file,
            changed_functions=changed_functions,
            affected_tests=sorted(affected),
            has_no_coverage=(len(affected) == 0),
        )

    def resolve(self, changed_files_with_functions: dict[str, list[str]]) -> ImpactReport:
        report = ImpactReport()
        for changed_file, functions in changed_files_with_functions.items():
            report.per_file.append(self.resolve_one(changed_file, functions))
        return report
