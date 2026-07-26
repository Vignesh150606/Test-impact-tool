from test_impact_tool.ast_analyzer import ASTAnalyzer

SOURCE = '''def add(a, b):
    return a + b


def multiply(a, b):
    return a * b


class Thing:
    def method_one(self):
        return 1

    def method_two(self):
        return 2
'''


def _write(tmp_path, content):
    p = tmp_path / "sample.py"
    p.write_text(content)
    return str(p)


def test_single_changed_function(tmp_path):
    path = _write(tmp_path, SOURCE)
    analyzer = ASTAnalyzer()
    # line 2 is inside add()'s body
    changed = analyzer.find_changed_symbols(path, [(2, 2)])
    assert [c.name for c in changed] == ["add"]


def test_no_overlap_returns_empty(tmp_path):
    path = _write(tmp_path, SOURCE)
    analyzer = ASTAnalyzer()
    # line 100 doesn't exist in this file - no symbol should match
    changed = analyzer.find_changed_symbols(path, [(100, 100)])
    assert changed == []


def test_nested_method_reports_both_class_and_method(tmp_path):
    path = _write(tmp_path, SOURCE)
    analyzer = ASTAnalyzer()
    # line 11 is inside Thing.method_one
    changed = analyzer.find_changed_symbols(path, [(11, 11)])
    names = {c.name for c in changed}
    # Both should be flagged: a method change is also a class-level change
    assert names == {"Thing", "method_one"}


def test_multiple_ranges_multiple_functions(tmp_path):
    path = _write(tmp_path, SOURCE)
    analyzer = ASTAnalyzer()
    changed = analyzer.find_changed_symbols(path, [(2, 2), (6, 6)])
    names = {c.name for c in changed}
    assert names == {"add", "multiply"}


def test_unparseable_file_returns_empty_not_error(tmp_path):
    path = _write(tmp_path, "def broken(:\n")
    analyzer = ASTAnalyzer()
    # Should fail safe, not raise
    changed = analyzer.find_changed_symbols(path, [(1, 1)])
    assert changed == []
