"""
Usage:
    python -m test_impact_tool --repo <path> --base <ref> [--head <ref>] [--max-depth N]

Typical real usage: cd into the target repo and just run
    python -m test_impact_tool --base main
--repo defaults to "." so this matches the spec's intended CLI shape;
--repo is mainly here so we can point at demo_repo/ during development
without cd-ing into it every time.
"""

from __future__ import annotations

import argparse
import os
import sys

from test_impact_tool.ast_analyzer import ASTAnalyzer
from test_impact_tool.diff_parser import DiffParser
from test_impact_tool.graph_builder import GraphBuilder
from test_impact_tool.impact_resolver import ImpactResolver


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="test_impact_tool",
        description="Map a git diff to the minimal set of tests that need to run.",
    )
    parser.add_argument("--repo", default=".", help="Path to the target repo (default: cwd)")
    parser.add_argument("--base", default="HEAD~1", help="Base git ref to diff from")
    parser.add_argument("--head", default="HEAD", help="Head git ref to diff to")
    parser.add_argument(
        "--max-depth", type=int, default=None,
        help="Cap transitive-closure BFS depth (default: unlimited - see impact_resolver docstring)",
    )
    return parser.parse_args(argv)


def run(args: argparse.Namespace) -> int:
    repo_path = os.path.abspath(args.repo)

    diff_parser = DiffParser(repo_path=repo_path, base_ref=args.base, head_ref=args.head)
    changed_files = diff_parser.get_changed_files_with_ranges()

    if not changed_files:
        print("No changed Python files found between "
              f"{args.base} and {args.head}. Nothing to run.")
        return 0

    ast_analyzer = ASTAnalyzer()
    changed_functions_by_file: dict[str, list[str]] = {}
    for cf in changed_files:
        full_path = os.path.join(repo_path, cf.path)
        symbols = ast_analyzer.find_changed_symbols(full_path, cf.changed_line_ranges)
        changed_functions_by_file[cf.path] = sorted({s.name for s in symbols})

    graph = GraphBuilder(repo_path).build()
    resolver = ImpactResolver(graph, max_depth=args.max_depth)
    report = resolver.resolve(changed_functions_by_file)

    _print_report(report, args)
    return 0


def _print_report(report, args: argparse.Namespace) -> None:
    print(f"Test Impact Analysis  ({args.base}..{args.head})")
    print("=" * 60)

    for fi in report.per_file:
        print(f"\nChanged file:      {fi.changed_file}")
        funcs = ", ".join(fi.changed_functions) if fi.changed_functions else "(whole-file change)"
        print(f"Changed functions: {funcs}")
        if fi.has_no_coverage:
            print("Affected tests:    ⚠ NO TEST COVERAGE FOUND")
        else:
            print("Affected tests:")
            for t in fi.affected_tests:
                print(f"  - {t}")

    print("\n" + "=" * 60)
    all_tests = report.all_affected_tests
    if all_tests:
        print(f"Suggested command ({len(all_tests)} test file(s)):")
        print("  pytest " + " ".join(all_tests))
    else:
        print("No affected tests found for any changed file.")

    if report.uncovered_files:
        print("\n⚠ Files with no test coverage (consider adding tests):")
        for f in report.uncovered_files:
            print(f"  - {f}")


def main() -> None:
    args = parse_args()
    sys.exit(run(args))


if __name__ == "__main__":
    main()
