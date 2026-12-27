from __future__ import annotations

import re
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

from ruamel.yaml import YAML

_CMD_PREFIX = r"(?:^|[;&|]\s*|\b(?:python3?|poetry\s+run|uv\s+run|pipenv\s+run|pdm\s+run|hatch\s+run|npx|npm\s+exec|yarn|pnpm|bunx)(?:\s+-m)?\s+)"

TOOL_PATTERNS: dict[str, re.Pattern[str]] = {
    "pytest": re.compile(_CMD_PREFIX + r"pytest\b"),
    "ruff": re.compile(_CMD_PREFIX + r"ruff\b"),
    "mypy": re.compile(_CMD_PREFIX + r"mypy\b"),
    "jest": re.compile(_CMD_PREFIX + r"jest\b"),
    "eslint": re.compile(_CMD_PREFIX + r"eslint\b"),
    "tsc": re.compile(_CMD_PREFIX + r"tsc\b"),
    "gitleaks": re.compile(_CMD_PREFIX + r"gitleaks\b"),
}

SUSPICIOUS_PATTERNS: dict[str, re.Pattern[str]] = {
    "or_true": re.compile(r"\|\|\s*true\b"),
}


@dataclass
class Gate:
    workflow: str
    workflow_name: str
    job: str
    step_name: str
    tool: str
    command: str
    continue_on_error: bool
    has_or_true: bool
    path_filters: list[str]
    path_ignores: list[str]


def _extract_path_rules(on_block: Any) -> tuple[list[str], list[str]]:
    paths: list[str] = []
    ignores: list[str] = []
    if not isinstance(on_block, dict):
        return paths, ignores

    for trigger in ("push", "pull_request"):
        cfg = on_block.get(trigger)
        if isinstance(cfg, dict):
            for p in cfg.get("paths") or []:
                if isinstance(p, str) and p not in paths:
                    paths.append(p)
            for p in cfg.get("paths-ignore") or []:
                if isinstance(p, str) and p not in ignores:
                    ignores.append(p)

    return paths, ignores


def _strip_comments(run_cmd: str) -> str:
    lines = [
        line for line in run_cmd.splitlines()
        if not line.lstrip().startswith("#")
    ]
    return "\n".join(lines)



_NPM_RUN_RE = re.compile(r"\b(?:npm|pnpm|yarn)\s+(?:run\s+)?([\w:-]+)")
_TOX_RE = re.compile(r"\btox\b")


def _load_package_scripts(repo_root: Path) -> dict[str, str]:
    import json

    pkg = repo_root / "package.json"
    if not pkg.is_file():
        return {}
    try:
        data = json.loads(pkg.read_text(encoding="utf-8"))
    except Exception:
        return {}
    scripts = data.get("scripts")
    return scripts if isinstance(scripts, dict) else {}


def _load_tox_commands(repo_root: Path) -> str:
    f = repo_root / "tox.ini"
    if not f.is_file():
        return ""
    try:
        lines = []
        for raw in f.read_text(encoding="utf-8").splitlines():
            s = raw.strip()
            s = re.sub(r"^commands\s*=\s*", "", s)
            s = re.sub(r"^\{env:[^:}]+:([^}]+)\}", r"\1", s)
            s = re.sub(r"^coverage\s+run\s+-m\s+", "", s)
            if s:
                lines.append(s)
        return "\n".join(lines)
    except Exception:
        return ""


def _expand_indirection(cleaned_cmd: str, pkg_scripts: dict[str, str], tox_text: str) -> str:
    expanded = [cleaned_cmd]
    queue = [(cleaned_cmd, 0)]
    seen_scripts: set[str] = set()
    added_tox = False

    while queue:
        chunk, depth = queue.pop(0)
        for line in chunk.splitlines():
            if depth < 4:
                for m in _NPM_RUN_RE.finditer(line):
                    script_name = m.group(1)
                    if script_name not in seen_scripts and script_name in pkg_scripts:
                        seen_scripts.add(script_name)
                        val = pkg_scripts[script_name]
                        if isinstance(val, str):
                            expanded.append(val)
                            queue.append((val, depth + 1))
            if not added_tox and _TOX_RE.search(line) and tox_text:
                added_tox = True
                expanded.append(tox_text)

    return "\n".join(expanded)


def scan_repo(repo_path: str | Path) -> list[dict[str, Any]]:
    repo_root = Path(repo_path)
    workflows_dir = repo_root / ".github" / "workflows"
    if not workflows_dir.is_dir():
        return []

    pkg_scripts = _load_package_scripts(repo_root)
    tox_text = _load_tox_commands(repo_root)
    yaml = YAML(typ="safe")
    gates: list[Gate] = []

    for wf_file in sorted(workflows_dir.glob("*.y*ml")):
        data = yaml.load(wf_file.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            continue

        workflow_name = str(data.get("name") or wf_file.stem)
        # Note: YAML 1.1 safe loader may parse `on:` as boolean True
        on_block = data.get("on", data.get(True))
        path_filters, path_ignores = _extract_path_rules(on_block)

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

                cleaned_cmd = _strip_comments(run_cmd)
                step_name = str(step.get("name") or f"step-{idx + 1}")
                step_coe = job_coe or bool(step.get("continue-on-error", False))
                has_or_true = bool(SUSPICIOUS_PATTERNS["or_true"].search(cleaned_cmd))

                effective_cmd = _expand_indirection(cleaned_cmd, pkg_scripts, tox_text)
                for tool, pattern in TOOL_PATTERNS.items():
                    if any(pattern.search(line) for line in effective_cmd.splitlines()):
                        gates.append(
                            Gate(
                                workflow=wf_file.name,
                                workflow_name=workflow_name,
                                job=str(job_id),
                                step_name=step_name,
                                tool=tool,
                                command=run_cmd.strip(),
                                continue_on_error=step_coe,
                                has_or_true=has_or_true,
                                path_filters=path_filters,
                                path_ignores=path_ignores,
                            )
                        )

    return [asdict(g) for g in gates]


if __name__ == "__main__":
    import json
    import sys

    target = sys.argv[1] if len(sys.argv) > 1 else "."
    print(json.dumps(scan_repo(target), indent=2))