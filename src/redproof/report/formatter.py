from __future__ import annotations

import json
from typing import Any


def format_terminal(verdicts: list[dict[str, Any]]) -> str:
    header = f"{'GATE':<20} {'CLASS':<10} {'STATUS':<14} REASON"
    lines = [header, "-" * len(header)]

    for v in verdicts:
        status = v["status"].upper() if v["status"] == "missed" else v["status"]
        lines.append(
            f"{v['tool']:<20} {v['canary_class']:<10} {status:<14} {v['reason']}"
        )

    return "\n".join(lines)


def format_json(verdicts: list[dict[str, Any]]) -> str:
    return json.dumps(verdicts, indent=2)


def format_markdown(verdicts: list[dict[str, Any]]) -> str:
    lines = [
        "| Gate | Class | Status | Reason |",
        "| --- | --- | --- | --- |",
    ]

    for v in verdicts:
        status = f"**{v['status'].upper()}**" if v["status"] == "missed" else v["status"]
        lines.append(f"| {v['tool']} | {v['canary_class']} | {status} | {v['reason']} |")

    return "\n".join(lines)
