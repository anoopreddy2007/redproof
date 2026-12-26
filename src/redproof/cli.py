from __future__ import annotations

import argparse
from pathlib import Path

from redproof.discover.scanner import scan_repo
from redproof.judge.evaluator import evaluate_routing, evaluate_run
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
    # Cache failed baselines per unique command so we don't re-copy & re-run broken commands
    failed_baselines: dict[str, int] = {}

    for gate in gates:
        tool = gate["tool"]
        cmd = gate["command"]
        defect_canary = build_defect_canary(repo, tool)
        vacuity_canary = build_vacuity_canary(repo, tool)

        if cmd in failed_baselines:
            for canary in (defect_canary, vacuity_canary):
                verdicts.append(
                    evaluate_run(
                        tool=f"{gate['job']} / {tool}",
                        canary_class=canary["canary_class"],
                        marker=canary["marker"],
                        baseline_exit_code=failed_baselines[cmd],
                        canary_exit_code=None,
                        canary_log="",
                    )
                )
        else:
            for canary in (defect_canary, vacuity_canary):
                outcome = run_canary_locally(repo, cmd, canary)
                if outcome["baseline_exit_code"] != 0:
                    failed_baselines[cmd] = outcome["baseline_exit_code"]
                verdict = evaluate_run(
                    tool=f"{gate['job']} / {tool}",
                    canary_class=canary["canary_class"],
                    marker=canary["marker"],
                    baseline_exit_code=outcome["baseline_exit_code"],
                    canary_exit_code=outcome["canary_exit_code"],
                    canary_log=outcome["canary_log"],
                )
                verdicts.append(verdict)
                if outcome["baseline_exit_code"] != 0:
                    # Short-circuit the second canary on this gate as well
                    other = vacuity_canary if canary is defect_canary else defect_canary
                    verdicts.append(
                        evaluate_run(
                            tool=f"{gate['job']} / {tool}",
                            canary_class=other["canary_class"],
                            marker=other["marker"],
                            baseline_exit_code=outcome["baseline_exit_code"],
                            canary_exit_code=None,
                            canary_log="",
                        )
                    )
                    break

        routing_verdict = evaluate_routing(
            tool=f"{gate['job']} / {tool}",
            target_path=defect_canary["target_path"],
            path_filters=gate.get("path_filters") or [],
            path_ignores=gate.get("path_ignores") or [],
        )
        verdicts.append(routing_verdict)

    if args.format == "json":
        print(format_json(verdicts))
    elif args.format == "markdown":
        print(format_markdown(verdicts))
    else:
        print(format_terminal(verdicts))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())