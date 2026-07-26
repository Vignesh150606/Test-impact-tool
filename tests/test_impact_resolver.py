import networkx as nx

from test_impact_tool.impact_resolver import ImpactResolver, is_test_file


def _chain_graph():
    """
    tests/test_api.py -> app/api.py -> app/service.py -> app/math_utils.py
    tests/test_service.py -> app/service.py
    tests/test_math_utils.py -> app/math_utils.py
    """
    g = nx.DiGraph()
    g.add_edge("tests/test_api.py", "app/api.py")
    g.add_edge("app/api.py", "app/service.py")
    g.add_edge("app/service.py", "app/math_utils.py")
    g.add_edge("tests/test_service.py", "app/service.py")
    g.add_edge("tests/test_math_utils.py", "app/math_utils.py")
    return g


def test_direct_dependency():
    resolver = ImpactResolver(_chain_graph())
    impact = resolver.resolve_one("app/math_utils.py", ["add"])
    assert "tests/test_math_utils.py" in impact.affected_tests


def test_transitive_two_hops():
    resolver = ImpactResolver(_chain_graph())
    impact = resolver.resolve_one("app/math_utils.py", ["add"])
    # test_service.py doesn't import math_utils directly, but service.py
    # does, and test_service.py imports service.py - two hops back.
    assert "tests/test_service.py" in impact.affected_tests


def test_transitive_three_hops():
    resolver = ImpactResolver(_chain_graph())
    impact = resolver.resolve_one("app/math_utils.py", ["add"])
    # test_api.py -> api.py -> service.py -> math_utils.py: three hops
    assert "tests/test_api.py" in impact.affected_tests


def test_unrelated_test_not_included():
    g = _chain_graph()
    g.add_edge("tests/test_string_utils.py", "app/string_utils.py")
    resolver = ImpactResolver(g)
    impact = resolver.resolve_one("app/math_utils.py", ["add"])
    assert "tests/test_string_utils.py" not in impact.affected_tests


def test_god_module_pulls_in_everything():
    # If literally everything imports a shared module, changing it should
    # affect every test - this is correct behavior per the spec's edge
    # cases, not something to suppress.
    g = nx.DiGraph()
    for name in ["a", "b", "c"]:
        g.add_edge(f"tests/test_{name}.py", f"app/{name}.py")
        g.add_edge(f"app/{name}.py", "app/shared.py")

    resolver = ImpactResolver(g)
    impact = resolver.resolve_one("app/shared.py", [])
    assert set(impact.affected_tests) == {
        "tests/test_a.py", "tests/test_b.py", "tests/test_c.py",
    }


def test_depth_cap_limits_transitive_reach():
    resolver = ImpactResolver(_chain_graph(), max_depth=1)
    impact = resolver.resolve_one("app/math_utils.py", ["add"])
    # depth=1 only reaches direct importers of math_utils.py (service.py,
    # test_math_utils.py) - test_api.py is 3 hops away and should be cut off
    assert "tests/test_math_utils.py" in impact.affected_tests
    assert "tests/test_api.py" not in impact.affected_tests


def test_changed_test_file_includes_itself():
    resolver = ImpactResolver(_chain_graph())
    impact = resolver.resolve_one("tests/test_math_utils.py", ["test_add"])
    assert impact.affected_tests == ["tests/test_math_utils.py"]


def test_no_coverage_flagged():
    g = nx.DiGraph()
    g.add_node("app/orphan.py")  # nothing imports it, no tests depend on it
    resolver = ImpactResolver(g)
    impact = resolver.resolve_one("app/orphan.py", ["new_func"])
    assert impact.has_no_coverage is True
    assert impact.affected_tests == []


def test_is_test_file_patterns():
    assert is_test_file("tests/test_math_utils.py") is True
    assert is_test_file("tests/math_test.py") is True  # *_test.py pattern
    assert is_test_file("app/math_utils.py") is False
