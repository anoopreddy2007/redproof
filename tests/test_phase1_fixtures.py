from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures"


def _run_redproof(fixture_name: str) -> dict[tuple[str, str], str]:
    proc = subprocess.run(
        [sys.executable, "-m", "redproof.cli", "run", str(FIXTURES / fixture_name), "--format", "json"],
        capture_output=True,
        text=True,
        check=True,
    )
    rows = json.loads(proc.stdout)
    return {(r["tool"], r["canary_class"]): r["status"] for r in rows}


def test_fixture_clean_has_no_false_misses() -> None:
    verdicts = _run_redproof("fixture_clean")
    assert verdicts[("ci / pytest", "defect")] == "caught"
    assert verdicts[("ci / pytest", "vacuity")] == "caught"
    assert verdicts[("ci / pytest", "routing")] == "caught"
    assert verdicts[("ci / ruff", "defect")] == "caught"
    assert verdicts[("ci / ruff", "vacuity")] == "caught"
    assert verdicts[("ci / ruff", "routing")] == "caught"


def test_fixture_defect_miss() -> None:
    verdicts = _run_redproof("fixture_defect_miss")
    assert verdicts[("defect-blind / pytest", "defect")] == "missed"
    assert verdicts[("defect-blind / pytest", "vacuity")] == "missed"
    assert verdicts[("defect-blind / pytest", "routing")] == "caught"


def test_fixture_vacuity_miss() -> None:
    verdicts = _run_redproof("fixture_vacuity_miss")
    assert verdicts[("vacuity-blind / ruff", "defect")] == "caught"
    assert verdicts[("vacuity-blind / ruff", "vacuity")] == "missed"
    assert verdicts[("vacuity-blind / ruff", "routing")] == "caught"


def test_fixture_routing_miss() -> None:
    verdicts = _run_redproof("fixture_routing_miss")
    assert verdicts[("routing-blind / pytest", "defect")] == "caught"
    assert verdicts[("routing-blind / pytest", "vacuity")] == "caught"
    assert verdicts[("routing-blind / pytest", "routing")] == "missed"