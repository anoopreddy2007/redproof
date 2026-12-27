from __future__ import annotations

import base64
import json
import os
import time
import urllib.error
import urllib.request
from typing import Any, Callable

API_BASE = "https://api.github.com"


def _default_request(
    method: str,
    url: str,
    token: str,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "User-Agent": "redproof",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=20) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw) if raw else {}


class _StripAuthRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new_req = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new_req is not None:
            new_req.remove_header("Authorization")
            new_req.remove_header("authorization")
        return new_req


def _default_fetch_text(url: str, token: str) -> str:
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "User-Agent": "redproof",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    opener = urllib.request.build_opener(_StripAuthRedirect())
    req = urllib.request.Request(url, headers=headers, method="GET")
    with opener.open(req, timeout=20) as resp:
        return resp.read().decode("utf-8", errors="replace")


def run_canary_remotely(
    owner: str,
    repo: str,
    canary: dict[str, Any],
    base_branch: str = "main",
    token: str | None = None,
    poll_interval_s: float = 5.0,
    timeout_s: float = 300.0,
    request_fn: Callable[[str, str, str, dict[str, Any] | None], dict[str, Any]] = _default_request,
) -> dict[str, Any]:
    """Plant a defect canary on a throwaway GitHub branch, wait for CI, and clean up.

    Returns a dict with: branch, commit_sha, conclusion, canary_exit_code, canary_log, cleaned_up.
    """
    gh_token = token or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not gh_token:
        raise ValueError("GITHUB_TOKEN (or GH_TOKEN) is required for remote canary runs.")

    target_path = canary.get("target_path")
    content = canary.get("content")
    marker = canary.get("marker", "redproof")
    if not target_path or content is None:
        raise ValueError("Remote runner currently supports file-based defect canaries.")

    short_id = marker.lower().replace("_", "-")[-12:]
    branch_name = f"redproof/canary-{short_id}"
    repo_url = f"{API_BASE}/repos/{owner}/{repo}"

    # 1. Resolve base branch SHA
    base_ref = request_fn("GET", f"{repo_url}/git/ref/heads/{base_branch}", gh_token, None)
    base_sha = base_ref["object"]["sha"]

    # 2. Create throwaway branch
    request_fn(
        "POST",
        f"{repo_url}/git/refs",
        gh_token,
        {"ref": f"refs/heads/{branch_name}", "sha": base_sha},
    )

    cleaned_up = False
    commit_sha = ""
    conclusion = "unknown"
    log_summary = ""

    try:
        # 3. Commit canary file
        encoded = base64.b64encode(content.encode("utf-8")).decode("ascii")
        commit_resp = request_fn(
            "PUT",
            f"{repo_url}/contents/{target_path}",
            gh_token,
            {
                "message": f"redproof: plant canary {marker}",
                "content": encoded,
                "branch": branch_name,
            },
        )
        commit_sha = commit_resp.get("commit", {}).get("sha", "")

        # 3b. Open a temporary PR so `pull_request`-only workflows trigger
        pr_number = None
        try:
            pr_resp = request_fn(
                "POST",
                f"{repo_url}/pulls",
                gh_token,
                {
                    "title": f"redproof: canary {marker}",
                    "head": branch_name,
                    "base": base_branch,
                    "body": "Temporary automated canary PR created by redproof. Safe to ignore; will close and delete automatically.",
                },
            )
            pr_number = pr_resp.get("number")
        except urllib.error.HTTPError:
            pr_number = None

        # 4. Poll check runs for commit_sha
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            checks = request_fn(
                "GET",
                f"{repo_url}/commits/{commit_sha}/check-runs",
                gh_token,
                None,
            )
            runs = checks.get("check_runs") or []
            if runs and all(r.get("status") == "completed" for r in runs):
                conclusions = [str(r.get("conclusion") or "unknown") for r in runs]
                if any(c in {"failure", "timed_out", "action_required"} for c in conclusions):
                    conclusion = "failure"
                elif all(c in {"success", "neutral", "skipped"} for c in conclusions):
                    conclusion = "success"
                else:
                    conclusion = conclusions[0]

                parts = []
                for r in runs:
                    name = r.get("name", "check")
                    out = r.get("output") or {}
                    title = out.get("title") or ""
                    summary = out.get("summary") or ""
                    parts.append(f"[{name}] {r.get('conclusion')}: {title} {summary}".strip())
                    job_id = r.get("id")
                    if job_id and r.get("conclusion") in {"failure", "timed_out"} and request_fn is _default_request:
                        try:
                            parts.append(_default_fetch_text(f"{repo_url}/actions/jobs/{job_id}/logs", gh_token))
                        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError):
                            pass
                    job_id = r.get("id")
                    if job_id and r.get("conclusion") in {"failure", "timed_out"} and request_fn is _default_request:
                        try:
                            parts.append(_default_fetch_text(f"{repo_url}/actions/jobs/{job_id}/logs", gh_token))
                        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError):
                            pass
                log_summary = "\n".join(parts)
                break

            time.sleep(poll_interval_s)
        else:
            conclusion = "timeout"
            log_summary = f"Timed out after {timeout_s}s waiting for check runs on {branch_name}."
    finally:
        # 5. Always close temporary PR (if opened) and delete throwaway branch
        if pr_number is not None:
            try:
                request_fn(
                    "PATCH",
                    f"{repo_url}/pulls/{pr_number}",
                    gh_token,
                    {"state": "closed"},
                )
            except urllib.error.HTTPError:
                pass
        try:
            request_fn("DELETE", f"{repo_url}/git/refs/heads/{branch_name}", gh_token, None)
            cleaned_up = True
        except urllib.error.HTTPError:
            cleaned_up = False

    canary_exit_code = 1 if conclusion == "failure" else (0 if conclusion == "success" else None)
    return {
        "branch": branch_name,
        "commit_sha": commit_sha,
        "conclusion": conclusion,
        "canary_exit_code": canary_exit_code,
        "canary_log": log_summary,
        "cleaned_up": cleaned_up,
    }


def run_vacuity_remotely(
    repo: str,
    target_dir: str,
    gh_token: str,
    base_branch: str = "main",
    timeout_s: int = 300,
    poll_interval_s: int = 5,
    request_fn=_default_request,
) -> dict:
    """Verify on real GitHub Actions that removing target_dir files fails CI."""
    import time
    import uuid

    repo_url = f"https://api.github.com/repos/{repo}"
    base_ref = request_fn("GET", f"{repo_url}/git/ref/heads/{base_branch}", gh_token, None)
    base_sha = base_ref["object"]["sha"]

    # Recursively list all files in target_dir on base_branch
    def _list_files(dir_path: str) -> list[dict]:
        entries = request_fn("GET", f"{repo_url}/contents/{dir_path}?ref={base_branch}", gh_token, None)
        if not isinstance(entries, list):
            return []
        files: list[dict] = []
        for entry in entries:
            if entry.get("type") == "file":
                files.append(entry)
            elif entry.get("type") == "dir":
                files.extend(_list_files(entry["path"]))
        return files

    files_to_delete = _list_files(target_dir)
    if not files_to_delete:
        return {
            "status": "inconclusive",
            "reason": f"no files found in '{target_dir}' on {base_branch}",
            "conclusion": None,
        }

    branch_name = f"redproof/vacuity-{uuid.uuid4().hex[:8]}"
    request_fn(
        "POST",
        f"{repo_url}/git/refs",
        gh_token,
        {"ref": f"refs/heads/{branch_name}", "sha": base_sha},
    )

    pr_number = None
    last_sha = base_sha
    try:
        # Delete each file in target_dir (including subdirectories) on the throwaway branch
        for entry in files_to_delete:
            del_resp = request_fn(
                "DELETE",
                f"{repo_url}/contents/{entry['path']}",
                gh_token,
                {
                    "message": f"redproof: vacuity canary remove {entry['path']}",
                    "sha": entry["sha"],
                    "branch": branch_name,
                },
            )
            last_sha = del_resp.get("commit", {}).get("sha", last_sha)

        # Open a temporary PR so pull_request-only workflows trigger
        try:
            pr_resp = request_fn(
                "POST",
                f"{repo_url}/pulls",
                gh_token,
                {
                    "title": f"redproof: vacuity canary ({target_dir})",
                    "head": branch_name,
                    "base": base_branch,
                    "body": "Temporary automated vacuity canary PR created by redproof. Safe to ignore; will close and delete automatically.",
                },
            )
            pr_number = pr_resp.get("number")
        except urllib.error.HTTPError:
            pr_number = None

        # Poll check runs for last_sha
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            resp = request_fn("GET", f"{repo_url}/commits/{last_sha}/check-runs", gh_token, None)
            runs = resp.get("check_runs", [])
            if runs and all(r.get("status") == "completed" for r in runs):
                conclusions = [r.get("conclusion") for r in runs]
                if any(c in {"failure", "timed_out"} for c in conclusions):
                    return {
                        "status": "caught",
                        "reason": f"check failed when '{target_dir}' was emptied",
                        "conclusion": "failure",
                    }
                if all(c == "success" for c in conclusions):
                    return {
                        "status": "missed",
                        "reason": f"check silently passed with '{target_dir}' emptied",
                        "conclusion": "success",
                    }
                return {
                    "status": "inconclusive",
                    "reason": f"unexpected conclusions: {conclusions}",
                    "conclusion": None,
                }
            time.sleep(poll_interval_s)

        return {
            "status": "inconclusive",
            "reason": "timed out waiting for vacuity check runs",
            "conclusion": None,
        }
    finally:
        if pr_number is not None:
            try:
                request_fn(
                    "PATCH",
                    f"{repo_url}/pulls/{pr_number}",
                    gh_token,
                    {"state": "closed"},
                )
            except urllib.error.HTTPError:
                pass
        try:
            request_fn("DELETE", f"{repo_url}/git/refs/heads/{branch_name}", gh_token, None)
        except urllib.error.HTTPError:
            pass


def select_matching_check_runs(runs: list[dict], job_name: str | None = None) -> list[dict]:
    """Filter check runs to those matching job_name (exact, matrix, or prefix)."""
    if not job_name:
        return runs
    target = job_name.strip().lower()
    matched = [
        r for r in runs
        if (name := (r.get("name") or "").strip().lower()) == target
        or name.startswith(f"{target} (")
        or name.startswith(f"{target} /")
        or f" / {target}" in name
    ]
    return matched if matched else runs
