from pathlib import Path

import pytest

from redproof.plant.canaries import build_defect_canary


@pytest.mark.parametrize("tool", ["pytest", "ruff", "mypy"])
def test_build_defect_canary_is_deterministic_and_has_marker(tool: str):
    repo = Path("fixtures/sample_repo")
    first = build_defect_canary(repo, tool)
    second = build_defect_canary(repo, tool)

    assert first == second
    assert first["marker"].startswith(f"REDPROOF_{tool.upper()}_")
    assert first["marker"].lower() in first["content"].lower()


def test_build_defect_canary_rejects_unknown_tool():
    with pytest.raises(ValueError):
        build_defect_canary("fixtures/sample_repo", "unknown_tool")
