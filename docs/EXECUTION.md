# Saved notebook execution and grading

`python -m runtime.grading --notebook <path>` grades a saved file with a fresh Python kernel. The CLI accepts a local notebook override for reference and failure-case verification; the API always uses the path in `notebook-assessment.json` and never accepts notebook paths from a caller.

The runner validates the saved `.ipynb`, snapshots the workspace and its data into a temporary directory, clears outputs and execution counts in the copy, seeds Python and NumPy, and starts a new `drip-python` kernel. It stops at the first unexpected cell exception, applies a per-cell timeout and a separate whole-notebook deadline, bounds notebook outputs and artifacts, and keeps the candidate's original file unchanged. The executed copy and bounded result artifacts are stored under `RESULTS_DIR/<runId>/`.

After candidate cells finish, a runtime-authored check cell exercises `clean_data` and `summarize_sales` with a fixed fixture and writes `check_artifacts.json`. A separate pytest process reads that JSON through `CHECK_ARTIFACTS_PATH`; it cannot see variables that live in the kernel process. Four checks contribute equally to the score. Candidate exceptions complete grading with a failed status and identify the zero-based failing cell. Infrastructure and timeout errors use `success: false` and a machine-readable `errorCode`.

## Run the CLI from PowerShell

Run these commands from the repository root after `docker compose build`. The reference and fixtures are mounted only into the disposable CLI container; they are excluded from the image and from the normal workspace template mount.

```powershell
$options = @(
  '--rm',
  '-e', 'ASSESSMENT_SLUG=sales-analysis',
  '-e', 'WORKSPACE_DIR=/opt/templates/sales-analysis',
  '-e', 'RESULTS_DIR=/home/coder/results',
  '--volume', './reference:/reference:ro',
  '--volume', './tests/fixtures:/fixtures:ro',
  '--entrypoint', '/opt/venv/bin/python'
)

docker compose run @options notebook-workspace -m runtime.grading --notebook /reference/sales-analysis.ipynb
docker compose run @options notebook-workspace -m runtime.grading --notebook /reference/wrong-no-dedup.ipynb
docker compose run @options notebook-workspace -m runtime.grading --notebook /opt/templates/sales-analysis/assessment.ipynb
docker compose run @options notebook-workspace -m runtime.grading --notebook /fixtures/cell-throws.ipynb
docker compose run @options notebook-workspace -m runtime.grading --notebook /fixtures/interactive-state-only.ipynb
docker compose run @options -e CELL_TIMEOUT_SECONDS=2 notebook-workspace -m runtime.grading --notebook /fixtures/cell-sleeps.ipynb
docker compose run @options -e EXECUTION_TIMEOUT_SECONDS=8 notebook-workspace -m runtime.grading --notebook /fixtures/notebook-sleeps.ipynb
docker compose run @options notebook-workspace -m runtime.grading --notebook /fixtures/output-flood.ipynb
```

For the timeout cleanup check, use the same mounts and environment with `/bin/sh` as the entrypoint:

```powershell
$timeoutOptions = @(
  '--rm',
  '-e', 'WORKSPACE_DIR=/opt/templates/sales-analysis',
  '-e', 'RESULTS_DIR=/home/coder/results',
  '-e', 'CELL_TIMEOUT_SECONDS=2',
  '--volume', './tests/fixtures:/fixtures:ro',
  '--entrypoint', '/bin/sh'
)
docker compose run @timeoutOptions notebook-workspace -c 'python -m runtime.grading --notebook /fixtures/cell-sleeps.ipynb; if pgrep -f "[i]pykernel_launcher" >/dev/null; then echo orphan_kernel_processes=FOUND; exit 91; else echo orphan_kernel_processes=none; fi'
```

The reference is expected to score 100. The deliberately incorrect no-dedup notebook is expected to score below 100 (it counts Books as 250 rather than 150). The untouched starter, thrown exception, and interactive-state-only notebook fail. The sleeping cell returns `CELL_TIMEOUT`; the long notebook returns `EXECUTION_TIMEOUT`; the output flood returns `OUTPUT_LIMIT`. The process-cleanup command should print `orphan_kernel_processes=none`.

The fixed fixture intentionally has the first `tx-2` amount as 50 and its duplicate row as 100. Keeping the first row yields Books 150; counting both produces Books 250, which makes the deduplication check observably fail.
