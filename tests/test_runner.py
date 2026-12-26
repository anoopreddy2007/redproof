from pathlib import Path

from redproof.plant.canaries import build_defect_canary
from redproof.run.local import run_canary_locally


def test_run_canary_locally_does_not_modify_source_repo(tmp_path: Path):
    repo = tmp_path / "mini_repo"
    repo.mkdir()
    (repo / "tests").mkdir()
    (repo / "tests" / "test_ok.py").write_text("def test_pass():\n    assert True\n", encoding="utf-8")

    canary = build_defect_canary(repo, "pytest")
    result = run_canary_locally(repo, "pytest -q", canary)

    assert result["baseline_exit_code"] == 0
    assert result["canary_exit_code"] != 0
    assert canary["marker"] in result["canary_log"]
    # Source repo must stay clean
    assert not (repo / canary["target_path"]).exists()
