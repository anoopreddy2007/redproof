from pathlib import Path

from redproof.discover.scanner import scan_repo


def test_scan_repo_detects_gates_and_blind_spots():
    fixture = Path(__file__).parent.parent / "fixtures" / "sample_repo"
    gates = scan_repo(fixture)

    assert len(gates) == 3

    by_tool = {g["tool"]: g for g in gates}

    assert by_tool["pytest"]["continue_on_error"] is False
    assert by_tool["pytest"]["has_or_true"] is False

    assert by_tool["ruff"]["continue_on_error"] is False
    assert by_tool["ruff"]["has_or_true"] is True

    assert by_tool["mypy"]["continue_on_error"] is True
    assert by_tool["mypy"]["has_or_true"] is False
