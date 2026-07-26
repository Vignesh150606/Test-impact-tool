"""
Parses a git diff into structured data: which files changed, and which
line ranges within each file changed (in NEW-file line numbering).

Design decision: we shell out to `git diff` directly via subprocess instead
of using GitPython. Two reasons, both worth saying out loud in an interview:
  1. One fewer dependency - subprocess + git is available anywhere git is.
  2. Total transparency - the exact git plumbing command we run is visible
     in the code, so anyone reviewing this can reproduce our output by
     copy-pasting the command into their own terminal.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field


# Matches unified diff hunk headers, e.g.:
#   @@ -5 +5,3 @@ def add(a, b):
#   @@ -13,0 +16,4 @@
# Old/new "count" is omitted by git when it equals 1, so it must be optional.
_HUNK_HEADER_RE = re.compile(
    r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@"
)


@dataclass
class ChangedFile:
    path: str
    # Inclusive (start, end) line ranges, in NEW-file line numbers.
    changed_line_ranges: list[tuple[int, int]] = field(default_factory=list)


class DiffParser:
    def __init__(self, repo_path: str, base_ref: str = "HEAD~1", head_ref: str = "HEAD"):
        self.repo_path = repo_path
        self.base_ref = base_ref
        self.head_ref = head_ref

    def _run_git(self, *args: str) -> str:
        result = subprocess.run(
            ["git", *args],
            cwd=self.repo_path,
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout

    def get_changed_files(self) -> list[str]:
        """
        --diff-filter=ACMR: Added, Copied, Modified, Renamed.
        Deliberately excludes Deleted (D) - a deleted file has no code left
        to run tests against, so it can't map to "changed functions".
        --find-renames: a pure rename (R) should not be treated as a
        delete+add; git detects this natively and we just have to ask for it.
        """
        output = self._run_git(
            "diff", "--name-only", "--diff-filter=ACMR", "--find-renames",
            f"{self.base_ref}..{self.head_ref}",
        )
        return [line.strip() for line in output.splitlines() if line.strip()]

    def get_changed_line_ranges(self, filepath: str) -> list[tuple[int, int]]:
        """
        -U0: zero lines of context, so the hunk headers alone tell us
        exactly which lines changed (no surrounding unchanged lines to
        filter out).
        """
        output = self._run_git(
            "diff", "-U0", f"{self.base_ref}..{self.head_ref}", "--", filepath,
        )
        ranges: list[tuple[int, int]] = []
        for line in output.splitlines():
            match = _HUNK_HEADER_RE.match(line)
            if not match:
                continue
            new_start = int(match.group(3))
            new_count = int(match.group(4)) if match.group(4) is not None else 1

            if new_count == 0:
                # Pure deletion: nothing was added on the new-file side, so
                # there's no new-file line span to point at directly. We
                # still probe the line *after which* the deletion happened,
                # because deleting code from inside a function body still
                # counts as changing that function - we just have no new
                # lines to anchor to, so we anchor to the boundary instead.
                ranges.append((new_start, new_start))
            else:
                ranges.append((new_start, new_start + new_count - 1))
        return ranges

    def get_changed_files_with_ranges(self) -> list[ChangedFile]:
        changed = []
        for path in self.get_changed_files():
            if not path.endswith(".py"):
                continue  # non-Python changes are out of scope for v1
            ranges = self.get_changed_line_ranges(path)
            changed.append(ChangedFile(path=path, changed_line_ranges=ranges))
        return changed
