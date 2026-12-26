from __future__ import annotations

import argparse
from pathlib import Path

from redproof.discover.scanner import scan_repo
from redproof.judge.evaluator import evaluate_run
from redproof.plant.canaries import build_defect_canary, build_vacuity_canary
from redproof.report.formatter import format_json, format_markdown, format_terminal
from redproof.run.local import run_canary_locally


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="redproof",
        description="Prove your GitHub Actions CI can go red by planting matching canaries.",
    )
    sub = parser.add_subparsers(dest="subcommand", required=True)

    run_p = sub.add_parser("run", help="Discover gates, plant canaries, and judge results.")
    run_p.add_argument("path", nargs="?", default=".", help="Path to repository (default: .)")
    run_p.add_argument(
        "--format",
        choices=["terminal", "json", "markdown"],
        default="terminal",
        help="Output format",
    )

    args = parser.parse_args(argv)
    repo = Path(args.path).resolve()

    gates = scan_repo(repo)
    if not gates:
        print(f"No supported gates (pytest, ruff, mypy) found in {repo}")
        return 0

    verdicts = []
    for gate in gates:
        tool = gate["tool"]
        for canary in (build_defect_canary(repo, tool), build_vacuity_canary(repo, tool)):
            outcome = run_canary_locally(repo, gate["command"], canary)
            verdict = evaluate_run(
                tool=f"{gate['job']} / {tool}",
                canary_class=canary["canary_class"],
                marker=canary["marker"],
                baseline_exit_code=outcome["baseline_exit_code"],
                canary_exit_code=outcome["canary_exit_code"],
                canary_log=outcome["canary_log"],
            )
            verdicts.append(verdict)

    if args.format == "json":
        print(format_json(verdicts))
    elif args.format == "markdown":
        print(format_markdown(verdicts))
    else:
        print(format_terminal(verdicts))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())