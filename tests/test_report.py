import json

from redproof.report.formatter import format_json, format_markdown, format_terminal

SAMPLE_VERDICTS = [
    {
        "tool": "pytest",
        "canary_class": "defect",
        "marker": "REDPROOF_PYTEST_abc",
        "status": "caught",
        "reason": "check failed and log named the planted canary",
        "exit_code": 1,
        "marker_found": True,
    },
    {
        "tool": "ruff",
        "canary_class": "defect",
        "marker": "REDPROOF_RUFF_abc",
        "status": "missed",
        "reason": "check passed despite planted canary",
        "exit_code": 0,
        "marker_found": False,
    },
]


def test_format_terminal():
    out = format_terminal(SAMPLE_VERDICTS)
    assert "GATE" in out
    assert "pytest" in out
    assert "caught" in out
    assert "MISSED" in out


def test_format_json():
    out = format_json(SAMPLE_VERDICTS)
    parsed = json.loads(out)
    assert len(parsed) == 2
    assert parsed[1]["status"] == "missed"


def test_format_markdown():
    out = format_markdown(SAMPLE_VERDICTS)
    assert "| Gate | Class | Status | Reason |" in out
    assert "**MISSED**" in out
