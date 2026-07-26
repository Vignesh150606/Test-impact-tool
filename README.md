# test-impact-tool

![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![Tests](https://img.shields.io/badge/tests-26%20passing-brightgreen)
![Dependencies](https://img.shields.io/badge/dependencies-networkx%20only-lightgrey)

<!--
Live CI badge — works once this is pushed to GitHub and the workflow
below has run at least once. Update <you>/<repo> if either differs.
![CI](https://github.com/<you>/test-impact-tool/actions/workflows/selective-tests.yml/badge.svg)
-->

A CLI tool that looks at a git diff and tells you the **minimal set of
test files** that actually need to run to validate that change — instead
of running your whole test suite on every commit.

Built as a demonstration project for SDET-style work: static analysis,
dependency-graph reasoning, and CI tooling — validated end-to-end against
a real repo with real, measured before/after numbers, not invented ones.

```
$ python -m test_impact_tool --repo demo_repo --base HEAD~1 --head HEAD

Test Impact Analysis  (HEAD~1..HEAD)
============================================================

Changed file:      app/math_utils.py
Changed functions: add
Affected tests:
  - tests/test_api.py
  - tests/test_math_utils.py
  - tests/test_service.py

============================================================
Suggested command (3 test file(s)):
  pytest tests/test_api.py tests/test_math_utils.py tests/test_service.py
```

**At a glance**

| | |
|---|---|
| Language | Python 3.11+, standard library `ast` — no bytecode tricks, no coverage plugin |
| Dependencies | `networkx` only |
| External services | None — fully local, offline static analysis |
| Validated | 26 unit tests, plus a real bug injected into a demo repo to confirm selective ≡ full suite on failures |
| Measured impact | 15 → 8 tests, ~5x wall-clock speedup on the bundled demo (numbers you can reproduce yourself, see below) |

## Table of contents

- [How it works](#how-it-works)
- [Quickstart](#quickstart)
- [Usage](#usage)
- [Walkthrough: a full sample workflow](#walkthrough-a-full-sample-workflow)
- [The demo repo and the benchmark](#the-demo-repo-and-the-benchmark)
- [Known limitations](#known-limitations)
- [Troubleshooting](#troubleshooting)
- [FAQ](#faq)
- [Project structure](#project-structure)
- [Extending it](#extending-it)
- [Resume bullet](#resume-bullet)

## How it works

```mermaid
flowchart TD
    diff(["git diff"]) -->|"changed files +\nchanged line ranges"| dp["Diff Parser"]
    dp -->|"which lines changed,\nper file"| aa["AST Analyzer"]
    aa -->|"which functions / classes\nactually changed"| ir["Impact Resolver"]

    repo(["whole repo\n(walked once)"]) --> gb["Import Graph Builder"]
    gb -->|"directed graph:\nfile → files it imports"| ir

    ir -->|"backward BFS:\nchanged file → every test that\ntransitively depends on it"| out(["selective test list\npytest test_a.py test_b.py ..."])

    style diff fill:#1f2937,stroke:#374151,color:#fff
    style repo fill:#1f2937,stroke:#374151,color:#fff
    style out fill:#065f46,stroke:#047857,color:#fff
```

Each stage is a separate, independently-tested module in
`test_impact_tool/`: `diff_parser.py`, `ast_analyzer.py`,
`graph_builder.py`, `impact_resolver.py`, wired together by `cli.py`.

Concretely, for one changed file:

1. **Diff Parser** shells out to `git diff` and tells us `app/math_utils.py`
   changed lines 6–8.
2. **AST Analyzer** parses `app/math_utils.py` and finds that lines 6–8 fall
   inside the function `add`.
3. **Graph Builder** has already walked every `.py` file in the repo once
   and built a directed graph of "file A imports file B" edges.
4. **Impact Resolver** does a backward BFS from `app/math_utils.py` in that
   graph — i.e. "who imports (something that imports (something that
   imports)) this file" — and keeps whichever of those are test files.

## Quickstart

**Prerequisites**

- Python 3.11 or newer (`python3 --version`)
- `git` installed and on your `PATH` (the tool shells out to it directly)
- No API keys, no environment variables, no external services

**Install**

```bash
git clone <this-repo-url>
cd test-impact-tool
python3 -m venv .venv
```

Activate the virtual environment:

| OS | Command |
|---|---|
| Linux / macOS (bash/zsh) | `source .venv/bin/activate` |
| Windows (PowerShell) | `.venv\Scripts\Activate.ps1` |
| Windows (cmd.exe) | `.venv\Scripts\activate.bat` |

Then:

```bash
pip install -e .
python -m test_impact_tool --help   # confirms it worked
```

## Usage

Typical real usage — from inside the repo you actually want to analyze:

```bash
cd your-target-repo
python -m test_impact_tool --base main
```

| Flag | Default | Meaning |
|---|---|---|
| `--repo <path>` | `.` | Path to the target repo being analyzed |
| `--base <ref>` | `HEAD~1` | Git ref to diff *from* |
| `--head <ref>` | `HEAD` | Git ref to diff *to* |
| `--max-depth N` | unlimited | Cap the backward-BFS depth (see `impact_resolver.py` docstring for why unlimited is the deliberate default) |

`--repo` exists so you can point the tool at another checkout (e.g.
`demo_repo/`) without `cd`-ing into it — most of the time you'll just
`cd` into your project and omit it.

## Walkthrough: a full sample workflow

This reproduces the exact numbers in this README, from a completely
fresh clone, so you can verify everything yourself.

```bash
git clone <this-repo-url>
cd test-impact-tool
python3 -m venv .venv && source .venv/bin/activate   # Windows: see table above
pip install -e .
pip install pytest   # only needed to run demo_repo's own tests

# demo_repo needs its own separate git history (see "The demo repo" below):
bash demo_repo/setup_demo_history.sh

python -m test_impact_tool --repo demo_repo --base HEAD~1 --head HEAD
```

Then actually run just that subset, and compare against the full suite:

```bash
cd demo_repo
python -m pytest -q                                                    # full suite: 15 tests
python -m pytest -q tests/test_api.py tests/test_math_utils.py tests/test_service.py  # selective: 8 tests
```

<details>
<summary><strong>Running the tool's own unit tests (26 of them, separate from demo_repo)</strong></summary>

```bash
cd test-impact-tool   # the outer repo root, not demo_repo
python -m pytest tests/ -v
```

</details>

## The demo repo and the benchmark

`demo_repo/` is a small, intentionally simple Flask-style app: five
modules (`math_utils`, `string_utils`, `validators`, `service`, `api`)
with a deliberate dependency chain (`api → service → math_utils`,
`api → string_utils`, `service → validators`), plus an independent
`reporting` module with slower tests standing in for expensive
integration tests (e.g. DB fixtures).

It has its **own** git history (`demo_repo/.git`, excluded from this
repo's own tracking — run `demo_repo/setup_demo_history.sh` to build it;
see that script's comments for why). That history ends with one isolated
real change: adding type validation to `add()` in `math_utils.py`.

**Measured result** (not estimated — run it yourself, numbers will match
within noise):

| | Test files | Tests run | Wall clock |
|---|---|---|---|
| Full suite | 5 | 15 | ~1.13s |
| Tool's selected subset | 3 | 8 | ~0.22s |

That's a **47% reduction in tests run** and a **~5x wall-clock speedup**
on this diff. The wall-clock gap only shows up meaningfully because
`reporting`'s tests simulate real integration-test cost (`time.sleep`
standing in for a DB call) — on a repo with only fast unit tests, process
startup overhead dominates and the wall-clock difference is negligible
even though the test-count reduction is still real. Both numbers are
reported here honestly rather than picking whichever one looks better.

<details>
<summary><strong>Correctness validation: proving selective testing doesn't hide real failures</strong></summary>

A real bug (an off-by-one in `service.compute_total`) was introduced on
a throwaway branch, and the tool's selected subset (2 files) reported
the *exact same* 3 failing tests as the full suite. The branch itself
was deleted to keep `demo_repo`'s shipped history clean; reproduce it
yourself:

```bash
cd demo_repo
git checkout -b throwaway-test
sed -i 's/total = add(a, b)/total = add(a, b) + 1  # injected bug/' app/service.py
git commit -am "inject bug"
python -m test_impact_tool --repo . --base HEAD~1 --head HEAD   # → suggests 2 files
python -m pytest -q                                              # full suite: same 3 failures
python -m pytest -q tests/test_api.py tests/test_service.py      # selective: same 3 failures
git checkout master && git branch -D throwaway-test               # clean up
```

</details>

## Known limitations

- **Dynamic imports** (`importlib.import_module(...)`, `__import__(...)`)
  are invisible to static AST analysis. This is exactly why CI still runs
  the full suite on `main` as a safety net (see
  `.github/workflows/selective-tests.yml`) — selective testing speeds up
  PR feedback, it is never the sole gate.
- **Non-Python changes** (config files, migrations, environment changes)
  are out of scope for v1 and aren't mapped to any tests.
- **New files with no existing tests** are flagged explicitly
  (`⚠ NO TEST COVERAGE FOUND`) rather than silently producing an empty,
  falsely-reassuring test list.
- **God-module effect**: if a test file imports something nearly every
  module depends on, changing that shared module will select nearly the
  whole suite. That's correct, conservative behavior, not a bug — see
  `impact_resolver.py`'s module docstring.
- Impact is resolved at **file granularity**, not full call-graph
  granularity. Reporting which functions changed is informational
  context in the CLI output, not a filter on which tests run.
- **Committed refs only, not working-tree diffs.** `--base`/`--head` are
  git refs — the tool diffs two points in history, not "my current
  uncommitted edits." See [`docs/INTEGRATING_WITH_A_REAL_PROJECT.md`](docs/INTEGRATING_WITH_A_REAL_PROJECT.md)
  for how this shapes where it fits in a workflow (pre-push/CI, not
  pre-commit).

## Troubleshooting

<details>
<summary><code>pip install -e .</code> fails with "Multiple top-level packages discovered in a flat-layout"</summary>

Fixed as of this version — `pyproject.toml` explicitly scopes package
discovery to `test_impact_tool`. If you still hit this on an older
checkout, add:
```toml
[tool.setuptools.packages.find]
include = ["test_impact_tool*"]
```
</details>

<details>
<summary><code>FileNotFoundError</code> pointing at a doubled-up path (e.g. <code>demo_repo/demo_repo/app/...</code>)</summary>

This means `demo_repo/.git` doesn't exist, so `git diff` fell through to
the *outer* repo's `.git` instead and reported paths relative to the
wrong root. Run `bash demo_repo/setup_demo_history.sh` first.
</details>

<details>
<summary><code>git: command not found</code></summary>

Install git and make sure it's on your `PATH` — the tool has no
fallback and needs the real `git` binary.
</details>

<details>
<summary>Windows: <code>.venv\Scripts\Activate.ps1</code> fails with a script-execution error</summary>

PowerShell blocks running local scripts by default. Run
`Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` once in
that terminal session, then retry activation. `cmd.exe`'s
`.venv\Scripts\activate.bat` doesn't have this restriction.
</details>

<details>
<summary>No affected tests found / <code>NO TEST COVERAGE FOUND</code></summary>

This is the tool doing its job correctly, not an error: either the
change genuinely has no test coverage, or `--base`/`--head` don't bound
the change you expect (double check with plain `git diff <base>..<head>`
first).
</details>

<details>
<summary>macOS: <code>pip install -e .</code> seems to hang</summary>

Likely a slow first-time `networkx` wheel resolution over a poor
connection, not a real hang — give it a minute, or pre-install with
`pip install networkx` first to see progress output.
</details>

## FAQ

<details>
<summary>Why shell out to <code>git</code> instead of using GitPython?</summary>

One fewer dependency, and total transparency — the exact plumbing
command run is visible in `diff_parser.py`, so anyone reviewing the
tool's output can reproduce it by pasting the same command into their
own terminal.
</details>

<details>
<summary>Why is BFS depth unlimited by default instead of capped?</summary>

A capped depth silently breaks recall for anything imported deep in the
chain. Unlimited is the safe default; `--max-depth` is an opt-in,
visible trade-off for teams that want speed over recall on a
pathologically deep or god-module-heavy graph. See
`impact_resolver.py`'s module docstring for the full reasoning.
</details>

<details>
<summary>How is this different from <code>pytest-testmon</code> or <code>pytest --picked</code>?</summary>

Those tools generally work at coverage or file-diff granularity within
a single pytest run. This tool is a standalone, framework-agnostic CLI
that reasons about the *import graph itself* ahead of time, so it can
tell you the subset to run *before* invoking pytest at all.
</details>

<details>
<summary>Can this run on a monorepo with non-Python code (e.g. a JS frontend next to a Python backend)?</summary>

Yes, but scope it with `--repo` at the Python package root, not the
monorepo root. `node_modules` is already skipped during the file walk,
but the tool only ever reasons about `.py` files. See
[`docs/INTEGRATING_WITH_A_REAL_PROJECT.md`](docs/INTEGRATING_WITH_A_REAL_PROJECT.md)
for a full worked example.
</details>

<details>
<summary>Does this replace my test suite?</summary>

No — it's a pre-merge speed optimization with a full-suite safety net
on `main`, not a replacement for running everything before a release.
See `.github/workflows/selective-tests.yml` for the intended split.
</details>

## Project structure

```
test-impact-tool/
├── pyproject.toml
├── README.md
├── LICENSE
├── test_impact_tool/
│   ├── diff_parser.py       # git diff + changed line ranges
│   ├── ast_analyzer.py      # changed functions/classes per file
│   ├── graph_builder.py     # import graph across the repo
│   ├── impact_resolver.py   # BFS reverse lookup, changed file -> tests
│   └── cli.py               # argparse entrypoint
├── tests/                   # unit tests for the TOOL itself (26 tests)
├── demo_repo/                # small target repo used for real measurements
├── docs/
│   └── INTEGRATING_WITH_A_REAL_PROJECT.md
└── .github/workflows/selective-tests.yml
```

## Extending it

Each module is independently testable, so adding to the tool usually
means touching one file plus its matching test file:

- **New CLI flag** → `cli.py`'s `parse_args`, wire it into `run()`.
- **New impact-selection rule** → `impact_resolver.py`; add a unit test
  in `tests/test_impact_resolver.py` using a small synthetic graph — no
  need to touch `demo_repo`.
- **New import syntax to recognize** (e.g. `importlib.import_module`
  calls) → `graph_builder.py`'s `build()` method, in the `ast.walk(tree)`
  loop.
- **New output format** (e.g. `--format json`) → `cli.py`'s
  `_print_report`; keep `resolve()`'s return value (an `ImpactReport`
  dataclass) format-agnostic so both text and JSON renderers can share it.

Run `python -m pytest tests/ -v` after any change — all 26 should stay
green.

## Resume bullet

> Built a static-analysis tool that maps git diffs to affected test files
> via AST parsing and import-graph traversal (BFS transitive closure),
> validated on a demo repo to correctly reduce test execution from 15 to
> 8 tests (~5x wall-clock speedup on integration-style tests) while
> preserving full pass/fail accuracy against the complete suite, verified
> by injecting a real regression and confirming identical failure
> detection between the full suite and the selected subset.

## License

MIT — see [LICENSE](LICENSE).
