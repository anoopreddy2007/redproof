# Phase 0: Repository Selection Rule

## Goal
Pick 15 public Python repositories using a fixed, reproducible rule to test whether real GitHub Actions CI gates miss defect or vacuity canaries that static linters (`zizmor`, `actionlint`, text search) do not catch.

## Inclusion criteria
- Primary language: Python
- Has `.github/workflows/*.yml` (or `.yaml`) running at least one of: `pytest`, `Ruff`, or `mypy`
- Active within the last 12 months (at least 1 commit since Dec 2025)
- License allows cloning and local inspection (OSI-approved)
- Stars: between 50 and 5,000 (avoids toy repos and massive monorepos with custom runners)

## Exclusion criteria
- Requires secrets, paid APIs, or external hardware to run baseline tests
- Uses self-hosted runners only
- Baseline CI is already red on the default branch

## Sampling method
1. Search GitHub with: `language:Python stars:50..5000 pushed:>2025-12-01`
2. Sort by recently updated.
3. Inspect repos in order and take the first 15 that meet all criteria above (record skipped repos and the reason).

## Gate criterion (end of Week 3)
At least **3 of 15 repos** must have a real missed defect or vacuity canary that `zizmor`, `actionlint`, and a search for `continue-on-error` / `|| true` did not report.
