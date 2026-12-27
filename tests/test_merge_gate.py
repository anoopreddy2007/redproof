from __future__ import annotations

from redproof.judge.merge_gate import evaluate_merge_gate


def test_merge_gate_caught_exact_job_name() -> None:
    res = evaluate_merge_gate("ci / pytest", "ci", ["ci", "lint"])
    assert res["canary_class"] == "merge_gate"
    assert res["status"] == "caught"


def test_merge_gate_caught_workflow_prefix() -> None:
    res = evaluate_merge_gate("test / pytest", "test", ["CI / test"], workflow_name="CI")
    assert res["status"] == "caught"


def test_merge_gate_missed_when_not_required() -> None:
    res = evaluate_merge_gate("lint / ruff", "lint", ["test"])
    assert res["status"] == "missed"
    assert "will not block merge" in res["reason"]


def test_merge_gate_inconclusive_when_unreadable() -> None:
    res = evaluate_merge_gate("ci / pytest", "ci", None)
    assert res["status"] == "inconclusive"