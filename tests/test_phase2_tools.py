from __future__ import annotations

from pathlib import Path

from redproof.discover.scanner import scan_repo
from redproof.plant.canaries import build_defect_canary, build_vacuity_canary


def test_discover_phase2_tools(tmp_path: Path) -> None:
    wf = tmp_path / ".github" / "workflows" / "ci.yml"
    wf.parent.mkdir(parents=True, exist_ok=True)
    wf.write_text(
        """name: JS & Security CI
on: [push, pull_request]
jobs:
  checks:
    runs-on: ubuntu-latest
    steps:
      - name: Test
        run: npx jest --ci
      - name: Lint
        run: npx eslint src
      - name: Typecheck
        run: npx tsc --noEmit
      - name: Secrets
        run: gitleaks detect --no-git
""",
        encoding="utf-8",
    )

    gates = scan_repo(tmp_path)
    tools = [g["tool"] for g in gates]
    assert tools == ["jest", "eslint", "tsc", "gitleaks"]


def test_phase2_defect_canaries_place_inside_expected_dirs(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()

    jest_c = build_defect_canary(tmp_path, "jest")
    eslint_c = build_defect_canary(tmp_path, "eslint")
    tsc_c = build_defect_canary(tmp_path, "tsc")
    gitleaks_c = build_defect_canary(tmp_path, "gitleaks")

    assert jest_c["target_path"].startswith("tests/")
    assert jest_c["target_path"].endswith(".test.js")
    assert eslint_c["target_path"].startswith("src/")
    assert eslint_c["target_path"].endswith(".js")
    assert tsc_c["target_path"].startswith("src/")
    assert tsc_c["target_path"].endswith(".ts")
    assert gitleaks_c["target_path"].startswith("src/")
    assert gitleaks_c["target_path"].endswith(".env")
    assert "NOT_A_REAL_KEY" in gitleaks_c["content"]


def test_phase2_vacuity_canaries_hide_expected_dirs(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()

    assert build_vacuity_canary(tmp_path, "jest")["hide_paths"] == ["tests"]
    assert build_vacuity_canary(tmp_path, "eslint")["hide_paths"] == ["src"]
    assert build_vacuity_canary(tmp_path, "tsc")["hide_paths"] == ["src"]
    assert build_vacuity_canary(tmp_path, "gitleaks")["hide_paths"] == ["src"]