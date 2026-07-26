from test_impact_tool.graph_builder import GraphBuilder


def _write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)


def test_absolute_from_import(tmp_path):
    _write(tmp_path / "pkg" / "__init__.py", "")
    _write(tmp_path / "pkg" / "mod_a.py", "def helper(): return 1\n")
    _write(tmp_path / "pkg" / "mod_b.py", "from pkg.mod_a import helper\n")

    graph = GraphBuilder(str(tmp_path)).build()
    assert ("pkg/mod_b.py", "pkg/mod_a.py") in graph.edges()


def test_plain_import(tmp_path):
    _write(tmp_path / "pkg" / "__init__.py", "")
    _write(tmp_path / "pkg" / "mod_a.py", "def helper(): return 1\n")
    _write(tmp_path / "pkg" / "mod_b.py", "import pkg.mod_a\n")

    graph = GraphBuilder(str(tmp_path)).build()
    assert ("pkg/mod_b.py", "pkg/mod_a.py") in graph.edges()


def test_relative_import_single_dot(tmp_path):
    _write(tmp_path / "pkg" / "__init__.py", "")
    _write(tmp_path / "pkg" / "mod_a.py", "def helper(): return 1\n")
    _write(tmp_path / "pkg" / "mod_b.py", "from .mod_a import helper\n")

    graph = GraphBuilder(str(tmp_path)).build()
    assert ("pkg/mod_b.py", "pkg/mod_a.py") in graph.edges()


def test_relative_import_bare_dots_submodule(tmp_path):
    # Regression test: "from .. import mod_a" imports mod_a as a NAME,
    # which is itself a submodule file, not just an attribute access on
    # the parent package's __init__.py. This was a real bug caught during
    # Day 1 development - a naive implementation only resolves the base
    # package and misses this edge entirely.
    _write(tmp_path / "pkg" / "__init__.py", "")
    _write(tmp_path / "pkg" / "mod_a.py", "def helper(): return 1\n")
    _write(tmp_path / "pkg" / "sub" / "__init__.py", "")
    _write(tmp_path / "pkg" / "sub" / "mod_c.py", "from .. import mod_a\n")

    graph = GraphBuilder(str(tmp_path)).build()
    assert ("pkg/sub/mod_c.py", "pkg/mod_a.py") in graph.edges()


def test_from_package_import_submodule(tmp_path):
    _write(tmp_path / "pkg" / "__init__.py", "")
    _write(tmp_path / "pkg" / "mod_a.py", "def helper(): return 1\n")
    _write(tmp_path / "pkg" / "mod_d.py", "from pkg import mod_a\n")

    graph = GraphBuilder(str(tmp_path)).build()
    assert ("pkg/mod_d.py", "pkg/mod_a.py") in graph.edges()


def test_external_stdlib_import_not_in_graph(tmp_path):
    _write(tmp_path / "pkg" / "__init__.py", "")
    _write(tmp_path / "pkg" / "mod_a.py", "import os\nimport pytest\n")

    graph = GraphBuilder(str(tmp_path)).build()
    # os and pytest aren't internal files, so no edges should point to them
    assert list(graph.successors("pkg/mod_a.py")) == []


def test_pycache_and_git_dirs_skipped(tmp_path):
    _write(tmp_path / "pkg" / "__init__.py", "")
    _write(tmp_path / "pkg" / "__pycache__" / "mod_a.cpython-312.pyc", "not real python")
    _write(tmp_path / ".git" / "objects" / "junk.py", "not a real file")

    graph = GraphBuilder(str(tmp_path)).build()
    assert all("__pycache__" not in n and n.split("/")[0] != ".git" for n in graph.nodes())
