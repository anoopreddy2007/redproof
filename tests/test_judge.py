from redproof.judge.evaluator import evaluate_run


def test_baseline_red_is_inconclusive():
    result = evaluate_run("pytest", "defect", "REDPROOF_PYTEST_abc", 1, 1, "REDPROOF_PYTEST_abc")
    assert result["status"] == "inconclusive"
    assert result["reason"] == "baseline run was red"


def test_canary_pass_is_missed():
    result = evaluate_run("ruff", "defect", "REDPROOF_RUFF_abc", 0, 0, "All checks passed!")
    assert result["status"] == "missed"
    assert result["marker_found"] is False


def test_canary_fail_with_marker_is_caught():
    log = "AssertionError: REDPROOF_PYTEST_abc"
    result = evaluate_run("pytest", "defect", "REDPROOF_PYTEST_abc", 0, 1, log)
    assert result["status"] == "caught"
    assert result["marker_found"] is True


def test_canary_fail_without_marker_is_inconclusive():
    log = "SyntaxError: invalid syntax"
    result = evaluate_run("mypy", "defect", "REDPROOF_MYPY_abc", 0, 1, log)
    assert result["status"] == "inconclusive"
    assert result["marker_found"] is False
    assert "did not name" in result["reason"]
