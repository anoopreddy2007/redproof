from redproof.judge.evaluator import evaluate_routing


def test_routing_no_filters_is_caught():
    res = evaluate_routing("pytest", "tests/test_redproof_canary.py", [], [])
    assert res["status"] == "caught"


def test_routing_excluded_by_paths_filter_is_missed():
    res = evaluate_routing("ruff", "redproof_canary_abc.py", ["src/**"], [])
    assert res["status"] == "missed"
    assert "excludes" in res["reason"]


def test_routing_matched_by_paths_ignore_is_missed():
    res = evaluate_routing("pytest", "tests/test_redproof_canary.py", [], ["tests/**"])
    assert res["status"] == "missed"
    assert "path-ignore" in res["reason"]