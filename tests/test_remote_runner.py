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