from __future__ import annotations

import fnmatch
from dataclasses import dataclass, asdict
from typing import Any


@dataclass
class Verdict:
    tool: str
    canary_class: str
    marker: str
    status: str  # "caught" | "missed" | "inconclusive"
    reason: str
    exit_code: int | None
    marker_found: bool


def evaluate_run(
    tool: str,
    canary_class: str,
    marker: str,
    baseline_exit_code: int,
    canary_exit_code: int | None,
    canary_log: str,
) -> dict[str, Any]:
    if baseline_exit_code != 0:
        verdict = Verdict(
            tool=tool,
            canary_class=canary_class,
            marker=marker,
            status="inconclusive",
            reason="baseline run was red",
            exit_code=canary_exit_code,
            marker_found=False,
        )
        return asdict(verdict)

    if canary_exit_code is None:
        verdict = Verdict(
            tool=tool,
            canary_class=canary_class,
            marker=marker,
            status="inconclusive",
            reason="canary run did not produce an exit code",
            exit_code=None,
            marker_found=False,
        )
        return asdict(verdict)

    if canary_class == "vacuity":
        if canary_exit_code == 0:
            status = "missed"
            reason = "check passed with nothing to inspect"
            marker_found = False
        else:
            status = "caught"
            reason = "check failed when target files were removed"
            marker_found = True
    else:
        marker_found = marker.lower() in (canary_log or "").lower()
        if canary_exit_code == 0:
            status = "missed"
            reason = "check passed despite planted canary"
        elif marker_found:
            status = "caught"
            reason = "check failed and log named the planted canary"
        else:
            status = "inconclusive"
            reason = "check failed, but log did not name the planted canary"

    verdict = Verdict(
        tool=tool,
        canary_class=canary_class,
        marker=marker,
        status=status,
        reason=reason,
        exit_code=canary_exit_code,
        marker_found=marker_found,
    )
    return asdict(verdict)


def evaluate_routing(
    tool: str,
    target_path: str,
    path_filters: list[str],
    path_ignores: list[str],
) -> dict[str, Any]:
    """Static routing check: would workflow path filters skip target_path?"""
    normalized = target_path.replace("\\", "/")

    if path_ignores and any(fnmatch.fnmatch(normalized, pat) for pat in path_ignores):
        status = "missed"
        reason = f"path-ignore matches {normalized}; job would be skipped"
    elif path_filters and not any(fnmatch.fnmatch(normalized, pat) for pat in path_filters):
        status = "missed"
        reason = f"path filter {path_filters} excludes {normalized}; job would be skipped"
    else:
        status = "caught"
        reason = "workflow triggers include target path"

    verdict = Verdict(
        tool=tool,
        canary_class="routing",
        marker=normalized,
        status=status,
        reason=reason,
        exit_code=None,
        marker_found=False,
    )
    return asdict(verdict)