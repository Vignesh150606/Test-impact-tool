# Integrating test-impact-tool into a real project (worked example: a pnpm + FastAPI monorepo)

This walks through wiring the tool into a project shaped like PlacePrep —
a monorepo with a Python/FastAPI `server/` package alongside a
TypeScript/React `client/` package — since that's the shape most people
reading this will actually have. Adjust paths for your own layout.

## 1. Scope check: what this tool can and can't see here

The tool's import graph is built entirely from Python's `ast` module —
it only ever parses `.py` files. In a mixed-language monorepo:

- **Covered:** any change inside `server/` (FastAPI routes, services,
  Pydantic models, etc.) → mapped to affected `server/tests/*.py` files.
- **Not covered:** anything in `client/` (`.ts`/`.tsx`). A change to a
  React component won't show up in the tool's output at all — not
  because it's broken, but because it's out of scope by design. Frontend
  changes need their own selection strategy (e.g. Vitest's own
  `--changed` flag, or just running the full client suite, which is
  usually fast enough not to need this).

Point `--repo` at the `server/` directory specifically, not the monorepo
root — otherwise the graph walk includes `client/` too, which just adds
noise (harmless, since non-`.py` files are skipped, but there's no
reason to walk it).

```bash
python -m test_impact_tool --repo server --base main
```

## 2. Installing it as a dev dependency

This tool isn't on PyPI, so install it straight from its repo once
you've pushed it to GitHub:

```bash
pip install "test-impact-tool @ git+https://github.com/<you>/test-impact-tool.git"
```

Add that to `server/requirements-dev.txt` (or your `pyproject.toml`
dev-dependency group) so it's reproducible for anyone else setting up
the project, not just a one-off local install.

## 3. Where it actually fits: PR-time and pre-push, not pre-commit

This is the one honest caveat worth being upfront about: **the tool
diffs two git refs — it has no concept of "my uncommitted working-tree
changes."** `--base`/`--head` default to `HEAD~1`/`HEAD`, i.e. two
*already-committed* points in history. Verified directly: making an
uncommitted edit and running the tool with defaults produces output
based entirely on the last two commits — the uncommitted edit is
invisible to it.

That rules out a literal `pre-commit` git hook ("tell me what to test
based on what I'm about to commit, before I commit it") without a small
addition to `diff_parser.py` (letting a single ref diff against the
working tree via `git diff <ref>` instead of always using the two-dot
`base..head` form) — which is a reasonable future extension, but not
something to bolt on speculatively.

What the tool is already validated for, and fits cleanly today:

**a) A `pre-push` git hook** — by push time you have real commits to
diff, which is exactly its native use case:

```bash
# server/.git/hooks/pre-push (chmod +x)
#!/usr/bin/env bash
cd "$(git rev-parse --show-toplevel)/server" || exit 1
python -m test_impact_tool --base origin/main --head HEAD > /tmp/impact.txt
cat /tmp/impact.txt
CMD=$(grep -A1 "Suggested command" /tmp/impact.txt | tail -1)
[ -n "$CMD" ] && eval "$CMD"
```

**b) CI on pull requests** — the tool's own repo already ships a
working example for exactly this
(`.github/workflows/selective-tests.yml`): run the selective subset on
`pull_request`, then run the *full* suite unconditionally on
`push`/merge to `main` as the real safety net. Copy that workflow,
change the working directory from `demo_repo` to `server`, and adjust
the checkout step's `fetch-depth: 0` (needed either way, since the tool
diffs against a base ref that must exist locally).

## 4. Reading the report during day-to-day development

The `⚠ NO TEST COVERAGE FOUND` line is worth treating as a real signal,
not noise — in an actively-developed backend, it usually means either
a genuinely new code path that needs a test, or an existing test that
imports the changed module indirectly in a way the static graph can't
see (e.g. via a fixture that isn't itself imported anywhere obvious).
Worth a quick look rather than an automatic override.

## 5. If dynamic imports become a real problem

FastAPI apps sometimes register routers or plugins dynamically. If that
pattern shows up in the codebase and selective testing starts missing
things, that's the trigger to revisit the "new import syntax to
recognize" extension point described in the main README's
[Extending it](../README.md#extending-it) section — not something to
preemptively build before it's actually needed.
