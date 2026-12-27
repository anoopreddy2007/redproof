from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

IGNORE_PATTERNS = shutil.ignore_patterns(
    ".git",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".venv",
    "node_modules",
    "dist",
    "build",
    ".next",
)


def _run_command(command: str, cwd: Path, timeout: int = 45) -> tuple[int | None, str]:
    try:
        proc = subprocess.run(
            command,
            cwd=cwd,
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        combined_log = (proc.stdout or "") + "\n" + (proc.stderr or "")
        return proc.returncode, combined_log.strip()
    except subprocess.TimeoutExpired as exc:
        out = (exc.stdout or "") + "\n" + (exc.stderr or "")
        return None, f"TIMEOUT after {timeout}s\n{out}".strip()


def _copy_repo(src: Path, dst: Path) -> None:
    try:
        shutil.copytree(
            src,
            dst,
            ignore=IGNORE_PATTERNS,
            ignore_dangling_symlinks=True,
        )
    except shutil.Error:
        pass


def run_baseline_locally(
    repo_path: str | Path,
    command: str,
    timeout: int = 45,
) -> tuple[int, str]:
    """Run a clean baseline once in a throwaway copy and return (exit_code, log)."""
    src = Path(repo_path).resolve()
    with tempfile.TemporaryDirectory(prefix="redproof_base_") as tmp_dir:
        work_dir = Path(tmp_dir) / src.name
        _copy_repo(src, work_dir)
        exit_code, log = _run_command(command, cwd=work_dir, timeout=timeout)
        return (exit_code if exit_code is not None else -1), log


def run_canary_locally(
    repo_path: str | Path,
    command: str,
    canary: dict[str, Any],
    timeout: int = 45,
    baseline_override: tuple[int, str] | None = None,
) -> dict[str, Any]:
    """Run a clean baseline (or reuse cached result), then apply a single canary."""
    src = Path(repo_path).resolve()

    with tempfile.TemporaryDirectory(prefix="redproof_") as tmp_dir:
        work_dir = Path(tmp_dir) / src.name
        _copy_repo(src, work_dir)

        # 1. Baseline run (reuse cached result if provided)
        if baseline_override is not None:
            baseline_exit, baseline_log = baseline_override
        else:
            raw_exit, baseline_log = _run_command(command, cwd=work_dir, timeout=timeout)
            baseline_exit = raw_exit if raw_exit is not None else -1

        if baseline_exit != 0:
            return {
                "baseline_exit_code": baseline_exit,
                "baseline_log": baseline_log,
                "canary_exit_code": None,
                "canary_log": "",
            }

        # 2. Apply canary inside the throwaway copy
        hide_paths = canary.get("hide_paths") or []
        if hide_paths:
            hidden_root = work_dir / ".redproof_hidden"
            hidden_root.mkdir(parents=True, exist_ok=True)
            for rel in hide_paths:
                target = work_dir / rel
                if target.exists():
                    shutil.move(str(target), str(hidden_root / Path(rel).name))
        elif canary.get("target_path"):
            target_file = work_dir / canary["target_path"]
            target_file.parent.mkdir(parents=True, exist_ok=True)
            target_file.write_text(canary["content"], encoding="utf-8")

        # 3. Canary run
        canary_exit, canary_log = _run_command(command, cwd=work_dir, timeout=timeout)
        return {
            "baseline_exit_code": baseline_exit,
            "baseline_log": baseline_log,
            "canary_exit_code": canary_exit,
            "canary_log": canary_log,
        }