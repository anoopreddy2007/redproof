from __future__ import annotations

from typing import Any

from redproof.run.remote import run_canary_remotely


def test_run_canary_remotely_failure_and_cleanup() -> None:
    calls: list[tuple[str, str]] = []

    def fake_request(
        method: str,
        url: str,
        token: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        calls.append((method, url))
        if method == "GET" and url.endswith("/git/ref/heads/main"):
            return {"object": {"sha": "abc123"}}
        if method == "POST" and url.endswith("/git/refs"):
            return {"ref": payload["ref"]}
        if method == "PUT" and "/contents/" in url:
            return {"commit": {"sha": "def456"}}
        if method == "POST" and url.endswith("/pulls"):
            return {"number": 1}
        if method == "PATCH" and url.endswith("/pulls/1"):
            return {"state": "closed"}
        if method == "GET" and url.endswith("/commits/def456/check-runs"):
            return {
                "check_runs": [
                    {
                        "name": "CI / test",
                        "status": "completed",
                        "conclusion": "failure",
                        "output": {
                            "title": "pytest failed",
                            "summary": "REDPROOF_PYTEST_DEFECT_12345",
                        },
                    }
                ]
            }
        if method == "DELETE" and "/git/refs/heads/redproof/canary-" in url:
            return {}
        raise AssertionError(f"Unexpected call: {method} {url}")

    result = run_canary_remotely(
        owner="octocat",
        repo="hello-world",
        canary={
            "marker": "REDPROOF_PYTEST_DEFECT_12345",
            "target_path": "tests/test_redproof_canary.py",
            "content": "def test_x(): assert False\n",
        },
        token="fake-token",
        poll_interval_s=0.0,
        request_fn=fake_request,
    )

    assert result["conclusion"] == "failure"
    assert result["canary_exit_code"] == 1
    assert "REDPROOF_PYTEST_DEFECT_12345" in result["canary_log"]
    assert result["cleaned_up"] is True
    assert any(m == "DELETE" for m, _ in calls)


def test_run_vacuity_remotely_caught():
    from redproof.run.remote import run_vacuity_remotely

    calls = []

    def fake_request(method, url, token, payload):
        calls.append((method, url))
        if method == "GET" and "/git/ref/heads/" in url:
            return {"object": {"sha": "base123"}}
        if method == "GET" and "/contents/tests" in url:
            return [{"type": "file", "path": "tests/test_a.py", "sha": "fsha1"}]
        if method == "POST" and url.endswith("/git/refs"):
            return {}
        if method == "DELETE" and "/contents/tests/test_a.py" in url:
            return {"commit": {"sha": "del456"}}
        if method == "POST" and url.endswith("/pulls"):
            return {"number": 7}
        if method == "GET" and "/commits/del456/check-runs" in url:
            return {"check_runs": [{"status": "completed", "conclusion": "failure"}]}
        if method == "PATCH" and url.endswith("/pulls/7"):
            return {"state": "closed"}
        if method == "DELETE" and "/git/refs/heads/" in url:
            return {}
        raise AssertionError(f"Unexpected call: {method} {url}")

    result = run_vacuity_remotely(
        repo="owner/repo",
        target_dir="tests",
        gh_token="tok",
        base_branch="main",
        poll_interval_s=0,
        request_fn=fake_request,
    )
    assert result["status"] == "caught"
    assert any(m == "PATCH" and u.endswith("/pulls/7") for m, u in calls)
    assert any(m == "DELETE" and "/git/refs/heads/" in u for m, u in calls)


def test_select_matching_check_runs_matrix_and_exact():
    from redproof.run.remote import select_matching_check_runs

    runs = [
        {"name": "lint", "conclusion": "success"},
        {"name": "test (3.11)", "conclusion": "failure"},
        {"name": "test (3.12)", "conclusion": "failure"},
    ]
    matched = select_matching_check_runs(runs, "test")
    assert [r["name"] for r in matched] == ["test (3.11)", "test (3.12)"]

    exact = select_matching_check_runs(runs, "lint")
    assert [r["name"] for r in exact] == ["lint"]

    fallback = select_matching_check_runs(runs, "nonexistent")
    assert len(fallback) == 3
