from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any


def fetch_required_checks(
    owner: str,
    repo: str,
    branch: str = "main",
    token: str | None = None,
) -> list[str] | None:
    """Fetch required status check contexts from GitHub branch protection.

    Returns None when the API cannot be read (e.g., missing token or 403/404).
    """
    gh_token = token or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    url = f"https://api.github.com/repos/{owner}/{repo}/branches/{branch}/protection/required_status_checks"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "redproof",
    }
    if gh_token:
        headers["Authorization"] = f"Bearer {gh_token}"

    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        return None

    contexts = list(data.get("contexts") or [])
    for check in data.get("checks") or []:
        ctx = check.get("context")
        if isinstance(ctx, str) and ctx not in contexts:
            contexts.append(ctx)
    return contexts


def evaluate_merge_gate(
    tool: str,
    job_id: str,
    required_checks: list[str] | None,
    workflow_name: str | None = None,
) -> dict[str, Any]:
    """Check whether a red result from `job_id` actually blocks merging."""
    if required_checks is None:
        return {
            "tool": tool,
            "canary_class": "merge_gate",
            "status": "inconclusive",
            "reason": "branch protection / required checks could not be read",
        }

    candidates = {job_id.strip().lower()}
    if workflow_name:
        candidates.add(f"{workflow_name.strip().lower()} / {job_id.strip().lower()}")

    normalized_required = {c.strip().lower() for c in required_checks if isinstance(c, str)}
    if candidates & normalized_required:
        matched = sorted(candidates & normalized_required)[0]
        return {
            "tool": tool,
            "canary_class": "merge_gate",
            "status": "caught",
            "reason": f"job matches required status check '{matched}'",
        }

    return {
        "tool": tool,
        "canary_class": "merge_gate",
        "status": "missed",
        "reason": f"job '{job_id}' is not in required status checks {required_checks}; red build will not block merge",
    }