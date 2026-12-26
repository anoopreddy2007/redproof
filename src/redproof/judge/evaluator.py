from __future__ import annotations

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