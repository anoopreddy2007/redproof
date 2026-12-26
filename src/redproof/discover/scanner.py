from __future__ import annotations

import re
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

from ruamel.yaml import YAML

TOOL_PATTERNS: dict[str, re.Pattern[str]] = {
    "pytest": re.compile(r"\bpytest\b"),
    "ruff": re.compile(r"\bruff\b"),
    "mypy": re.compile(r"\bmypy\b"),
}

SUSPICIOUS_PATTERNS: dict[str, re.Pattern[str]] = {
    "or_true": re.compile(r"\|\|\s*true\b"),
}


@dataclass
class Gate:
    workflow: str
    job: str
    step_name: str
    tool: str
    command: str
    continue_on_error: bool
    has_or_true: bool


def scan_repo(repo_path: str | Path) -> list[dict[str, Any]]:
    workflows_dir = Path(repo_path) / ".github" / "workflows"
    if not workflows_dir.is_dir():
        return []

    yaml = YAML(typ="safe")
    gates: list[Gate] = []

    for wf_file in sorted(workflows_dir.glob("*.y*ml")):
        data = yaml.load(wf_file.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            continue

        jobs = data.get("jobs") or {}
        if not isinstance(jobs, dict):
            continue

        for job_id, job in jobs.items():
            if not isinstance(job, dict):
                continue
            job_coe = bool(job.get("continue-on-error", False))
            steps = job.get("steps") or []
            if not isinstance(steps, list):
                continue

            for idx, step in enumerate(steps):
                if not isinstance(step, dict):
                    continue
                run_cmd = step.get("run")
                if not isinstance(run_cmd, str):
                    continue

                step_name = str(step.get("name") or f"step-{idx + 1}")
                step_coe = job_coe or bool(step.get("continue-on-error", False))
                has_or_true = bool(SUSPICIOUS_PATTERNS["or_true"].search(run_cmd))

                for tool, pattern in TOOL_PATTERNS.items():
                    if pattern.search(run_cmd):
                        gates.append(
                            Gate(
                                workflow=wf_file.name,
                                job=str(job_id),
                                step_name=step_name,
                                tool=tool,
                                command=run_cmd.strip(),
                                continue_on_error=step_coe,
                                has_or_true=has_or_true,
                            )
                        )

    return [asdict(g) for g in gates]


if __name__ == "__main__":
    import json
    import sys

    target = sys.argv[1] if len(sys.argv) > 1 else "."
    print(json.dumps(scan_repo(target), indent=2))
