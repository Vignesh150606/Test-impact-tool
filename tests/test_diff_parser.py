import subprocess

import pytest

from test_impact_tool.diff_parser import DiffParser


def _git(repo, *args):
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


@pytest.fixture
def temp_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test")

    (repo / "a.py").write_text("def foo():\n    return 1\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "initial")

    (repo / "a.py").write_text("def foo():\n    return 2\n")
    (repo / "b.py").write_text("def bar():\n    return 3\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "second")

    return str(repo)


def test_get_changed_files(temp_repo):
    parser = DiffParser(repo_path=temp_repo, base_ref="HEAD~1", head_ref="HEAD")
    changed = parser.get_changed_files()
    assert set(changed) == {"a.py", "b.py"}


def test_get_changed_line_ranges_modified_file(temp_repo):
    parser = DiffParser(repo_path=temp_repo, base_ref="HEAD~1", head_ref="HEAD")
    ranges = parser.get_changed_line_ranges("a.py")
    # only line 2 (the "return" line) actually changed
    assert ranges == [(2, 2)]


def test_get_changed_line_ranges_new_file(temp_repo):
    parser = DiffParser(repo_path=temp_repo, base_ref="HEAD~1", head_ref="HEAD")
    ranges = parser.get_changed_line_ranges("b.py")
    assert ranges == [(1, 2)]


def test_get_changed_files_with_ranges_filters_non_python(temp_repo):
    from pathlib import Path
    Path(temp_repo, "notes.txt").write_text("hello\n")
    _git(temp_repo, "add", "-A")
    _git(temp_repo, "commit", "-q", "-m", "add notes")

    parser = DiffParser(repo_path=temp_repo, base_ref="HEAD~1", head_ref="HEAD")
    result = parser.get_changed_files_with_ranges()
    assert [cf.path for cf in result] == []  # notes.txt filtered out, no .py changed


def test_rename_detected_not_delete_add(temp_repo):
    # A pure rename should show up as a rename, not confuse get_changed_files
    subprocess.run(["git", "mv", "b.py", "b_renamed.py"], cwd=temp_repo, check=True, capture_output=True)
    _git(temp_repo, "commit", "-q", "-m", "rename b.py")

    parser = DiffParser(repo_path=temp_repo, base_ref="HEAD~1", head_ref="HEAD")
    changed = parser.get_changed_files()
    assert "b_renamed.py" in changed
