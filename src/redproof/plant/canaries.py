from __future__ import annotations

import hashlib
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any


@dataclass
class Canary:
    tool: str
    canary_class: str
    marker: str
    target_path: str
    content: str
    description: str


def _make_marker(tool: str, canary_class: str, repo_name: str) -> str:
    digest = hashlib.sha256(f"{tool}:{canary_class}:{repo_name}".encode()).hexdigest()[:10]
    return f"REDPROOF_{tool.upper()}_{digest}"


def build_defect_canary(repo_path: str | Path, tool: str) -> dict[str, Any]:
    repo = Path(repo_path).resolve()
    marker = _make_marker(tool, "defect", repo.name)

    if tool == "pytest":
        canary = Canary(
            tool="pytest",
            canary_class="defect",
            marker=marker,
            target_path="tests/test_redproof_canary.py",
            content=(
                f"def test_{marker.lower()}():\n"
                f'    assert False, "{marker}"\n'
            ),
            description="Failing pytest test with unique marker in assertion message",
        )
    elif tool == "ruff":
        canary = Canary(
            tool="ruff",
            canary_class="defect",
            marker=marker,
            target_path=f"redproof_canary_{marker.lower()}.py",
            content=(
                f"import os  # noqa: ERA001\n"
                f"def {marker.lower()}():\n"
                f"    unused_var = 1\n"
            ),
            description="Unused import (F401) and unused variable (F841) with unique marker name",
        )
    elif tool == "mypy":
        canary = Canary(
            tool="mypy",
            canary_class="defect",
            marker=marker,
            target_path=f"redproof_canary_{marker.lower()}.py",
            content=(
                f"def {marker.lower()}(x: int) -> str:\n"
                f"    return x\n"
            ),
            description="Type mismatch (returning int from str function) with unique marker name",
        )
    else:
        raise ValueError(f"Unsupported tool for canary generation: {tool}")

    return asdict(canary)
