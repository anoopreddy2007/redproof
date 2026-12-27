# redproof

Prove your GitHub Actions CI can actually go red by planting matching canaries.

`redproof` discovers CI gates in `.github/workflows/*.yml`, plants deterministic canaries, and flags blind spots across four classes:

- **defect** — verifies a real failing check exits non-zero and names the canary marker in logs.
- **vacuity** — hides target files/directories to verify the check doesn't silently pass when nothing runs.
- **routing** — checks `paths` / `paths-ignore` filters to ensure PRs touching target files trigger the job.
- **merge_gate** — checks GitHub branch protection required status checks to confirm a red job blocks merging.

## Supported Tools
- Python: `pytest`, `ruff`, `mypy`
- JS / TS: `jest`, `eslint`, `tsc`
- Security: `gitleaks`

## Install
```bash
pip install -e ".[dev]"
```

## Usage

### Local audit
```bash
redproof run .
redproof run path/to/repo --format json
redproof run path/to/repo --format markdown --workers 4
```

### Include `merge_gate` check (GitHub API)
```bash
export GITHUB_TOKEN="<your-token>"
redproof run path/to/repo --repo owner/name --branch main
```

### Remote canary run (throwaway GitHub branch + temporary PR)
```bash
export GITHUB_TOKEN="<your-token>"
redproof run path/to/repo --remote --repo owner/name --branch main
```

Creates a temporary `redproof/canary-*` branch and PR so `pull_request` workflows trigger on real GitHub Actions runners, fetches the raw job log to verify the canary marker (stripping auth headers on GitHub's 302 redirect), then closes the PR and deletes the branch automatically.

### Fail CI on blind spots
```bash
redproof run . --fail-on-miss
```
Exits with code `1` if any verdict is `missed`.

## Testing
```bash
pytest -q
```