from __future__ import annotations
import os

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from redproof.discover.scanner import scan_repo
from redproof.judge.evaluator import evaluate_routing, evaluate_run
from redproof.judge.merge_gate import evaluate_merge_gate, fetch_required_checks
from redproof.plant.canaries import build_defect_canary, build_vacuity_canary
from redproof.report.formatter import format_json, format_markdown, format_terminal
from redproof.run.local import run_baseline_locally, run_canary_locally
from redproof.run.remote import run_canary_remotely, run_vacuity_remotely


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
    run_p.add_argument(
        "--workers",
        type=int,
        default=4,
        help="Max parallel workers for baseline and canary runs (default: 4)",
    )
    run_p.add_argument(
        "--repo",
        default=None,
        help="Optional GitHub repo (owner/name) to check required status checks (merge_gate)",
    )
    run_p.add_argument(
        "--branch",
        default="main",
        help="Branch name for merge_gate check (default: main)",
    )
    run_p.add_argument(
        "--remote",
        action="store_true",
        help="Run defect canaries on a throwaway GitHub branch (requires --repo and GITHUB_TOKEN)",
    )
    run_p.add_argument(
        "--fail-on-miss",
        action="store_true",
        help="Exit with code 1 if any gate verdict is 'missed'",
    )

    args = parser.parse_args(argv)
    repo = Path(args.path).resolve()

    gates = scan_repo(repo)
    if not gates:
        if args.format == "json":
            import json
            print(json.dumps({"verdicts": []}, indent=2))
        else:
            print(f"No supported gates (pytest, ruff, mypy, jest, eslint, tsc, gitleaks) found in {repo}")
        return 0

    max_workers = max(1, args.workers)

    if args.remote:
        if not args.repo or "/" not in args.repo:
            print("Error: --remote requires --repo owner/name")
            return 2
        owner, repo_name = args.repo.split("/", 1)
        required_checks = fetch_required_checks(owner, repo_name, branch=args.branch)
        verdicts = []
        for gate in gates:
            tool = gate["tool"]
            defect_canary = build_defect_canary(repo, tool)
            outcome = run_canary_remotely(
                owner=owner,
                repo=repo_name,
                canary=defect_canary,
                base_branch=args.branch,
            )
            verdicts.append(
                evaluate_run(
                    tool=f"{gate['job']} / {tool}",
                    canary_class="defect",
                    marker=defect_canary["marker"],
                    baseline_exit_code=0,
                    canary_exit_code=outcome["canary_exit_code"],
                    canary_log=outcome["canary_log"],
                )
            )
            verdicts.append(
                {
                    "tool": f"{gate['job']} / {tool}",
                    "canary_class": "vacuity",
                    **(lambda vr: {"status": vr["status"], "reason": vr["reason"]})(
                        run_vacuity_remotely(
                            repo=args.repo,
                            target_dir="tests",
                            gh_token=os.environ.get("GITHUB_TOKEN", ""),
                            base_branch=args.branch,
                        )
                    ),
                }
            )
            verdicts.append(
                evaluate_routing(
                    tool=f"{gate['job']} / {tool}",
                    target_path=defect_canary["target_path"],
                    path_filters=gate.get("path_filters") or [],
                    path_ignores=gate.get("path_ignores") or [],
                )
            )
            verdicts.append(
                evaluate_merge_gate(
                    tool=f"{gate['job']} / {tool}",
                    job_id=gate["job"],
                    required_checks=required_checks,
                    workflow_name=gate.get("workflow_name"),
                )
            )

        if args.format == "json":
            print(format_json(verdicts))
        elif args.format == "markdown":
            print(format_markdown(verdicts))
        else:
            print(format_terminal(verdicts))
        if args.fail_on_miss and any(v.get("status") == "missed" for v in verdicts):
            return 1
        return 0

    required_checks: list[str] | None = None
    if args.repo and "/" in args.repo:
        owner, repo_name = args.repo.split("/", 1)
        required_checks = fetch_required_checks(owner, repo_name, branch=args.branch)

    # 1. Run each unique baseline command once (green or red)
    unique_cmds = list(dict.fromkeys(g["command"] for g in gates))
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        baseline_futures = {
            cmd: pool.submit(run_baseline_locally, repo, cmd)
            for cmd in unique_cmds
        }
        baselines = {cmd: fut.result() for cmd, fut in baseline_futures.items()}

    # 2. Build tasks for all gates while keeping deterministic output order
    gate_plans = []
    for gate in gates:
        tool = gate["tool"]
        cmd = gate["command"]
        defect_canary = build_defect_canary(repo, tool)
        vacuity_canary = build_vacuity_canary(repo, tool)
        gate_plans.append((gate, tool, cmd, defect_canary, vacuity_canary))

    # 3. Execute canary runs in parallel only for commands with green baselines
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        canary_futures: dict[tuple[int, int], object] = {}
        for idx, (gate, tool, cmd, defect_canary, vacuity_canary) in enumerate(gate_plans):
            base_exit, _ = baselines[cmd]
            if base_exit == 0:
                canary_futures[(idx, 0)] = pool.submit(
                    run_canary_locally, repo, cmd, defect_canary, baseline_override=baselines[cmd]
                )
                canary_futures[(idx, 1)] = pool.submit(
                    run_canary_locally, repo, cmd, vacuity_canary, baseline_override=baselines[cmd]
                )

        # 4. Collect verdicts in original gate order
        verdicts = []
        for idx, (gate, tool, cmd, defect_canary, vacuity_canary) in enumerate(gate_plans):
            base_exit, _ = baselines[cmd]
            for c_idx, canary in enumerate((defect_canary, vacuity_canary)):
                if base_exit != 0:
                    verdicts.append(
                        evaluate_run(
                            tool=f"{gate['job']} / {tool}",
                            canary_class=canary["canary_class"],
                            marker=canary["marker"],
                            baseline_exit_code=base_exit,
                            canary_exit_code=None,
                            canary_log="",
                        )
                    )
                else:
                    outcome = canary_futures[(idx, c_idx)].result()
                    verdicts.append(
                        evaluate_run(
                            tool=f"{gate['job']} / {tool}",
                            canary_class=canary["canary_class"],
                            marker=canary["marker"],
                            baseline_exit_code=outcome["baseline_exit_code"],
                            canary_exit_code=outcome["canary_exit_code"],
                            canary_log=outcome["canary_log"],
                        )
                    )

            routing_verdict = evaluate_routing(
                tool=f"{gate['job']} / {tool}",
                target_path=defect_canary["target_path"],
                path_filters=gate.get("path_filters") or [],
                path_ignores=gate.get("path_ignores") or [],
            )
            verdicts.append(routing_verdict)

            if args.repo:
                verdicts.append(
                    evaluate_merge_gate(
                        tool=f"{gate['job']} / {tool}",
                        job_id=gate["job"],
                        required_checks=required_checks,
                        workflow_name=gate.get("workflow_name"),
                    )
                )

    if args.format == "json":
        print(format_json(verdicts))
    elif args.format == "markdown":
        print(format_markdown(verdicts))
    else:
        print(format_terminal(verdicts))

    if args.fail_on_miss and any(v.get("status") == "missed" for v in verdicts):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
