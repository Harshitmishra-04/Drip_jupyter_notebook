# Notebook Workspace

A local, containerized Jupyter notebook workspace for the DRIP notebook-assessment prototype. It combines code-server with Python/Jupyter extensions and a fresh-kernel grading runtime. The grader executes the **saved notebook on disk**; unsaved browser edits and state from an earlier interactive kernel are not included.

## Start the sales analysis workspace

Requirements: Docker Desktop with the Linux container engine, Docker Compose v2, and enough disk space for the pinned base image and Python packages.

PowerShell:

```powershell
docker compose build
docker compose up -d
docker compose ps
```

Linux/macOS shell:

```sh
docker compose build
docker compose up -d
docker compose ps
```

Open [http://127.0.0.1:8080](http://127.0.0.1:8080). The starter notebook is `assessment.ipynb`; the selected kernel is **Python (DRIP)** (`drip-python`) using `/opt/venv/bin/python`. Compose stores the workspace and grading results in named volumes. `docker compose down` keeps both; `docker compose up -d` reuses them. The starter template is copied only when the selected workspace volume is empty, so later starts preserve edits.

To inspect service logs or stop the services:

```powershell
docker compose logs -f notebook-workspace
docker compose down
```

`docker compose down -v` deletes the named volumes and all saved workspace/results data. Use it only when you intentionally want to erase them.

## Start the second template

Use a separate Compose project name so the stats template receives a fresh named workspace volume instead of the sales workspace volume.

PowerShell:

```powershell
$env:ASSESSMENT_SLUG = 'stats-analysis'
docker compose -p notebook-stats up -d --build
docker compose -p notebook-stats ps
```

Linux/macOS shell:

```sh
ASSESSMENT_SLUG=stats-analysis docker compose -p notebook-stats up -d --build
docker compose -p notebook-stats ps
```

Open the same local URL after stopping the sales project if both claim port 8080. Each Compose project has independent named volumes. A template needing packages beyond the locked runtime requires a separately derived image with its own pinned dependency set; templates do not install packages at run time.

## Verify grading

Build the image first. The commands below run the reference, wrong answer, starter, and failure fixtures in disposable containers; their detailed expected outcomes are in [docs/EXECUTION.md](docs/EXECUTION.md).

```powershell
$options = @('--rm', '-e', 'ASSESSMENT_SLUG=sales-analysis', '-e', 'WORKSPACE_DIR=/opt/templates/sales-analysis', '-e', 'RESULTS_DIR=/home/coder/results', '--volume', './reference:/reference:ro', '--volume', './tests/fixtures:/fixtures:ro', '--entrypoint', '/opt/venv/bin/python')
docker compose run @options notebook-workspace -m runtime.grading --notebook /reference/sales-analysis.ipynb
docker compose run @options notebook-workspace -m runtime.grading --notebook /reference/wrong-no-dedup.ipynb
docker compose run @options notebook-workspace -m runtime.grading --notebook /opt/templates/sales-analysis/assessment.ipynb
docker compose run @options -e CELL_TIMEOUT_SECONDS=2 notebook-workspace -m runtime.grading --notebook /fixtures/cell-sleeps.ipynb
docker compose run @options -e EXECUTION_TIMEOUT_SECONDS=8 notebook-workspace -m runtime.grading --notebook /fixtures/notebook-sleeps.ipynb
docker compose run @options notebook-workspace -m runtime.grading --notebook /fixtures/output-flood.ipynb
```

Internal endpoints are documented in [docs/API.md](docs/API.md). Port 9090 is exposed only to the Compose network, not published on the host.

## Trust and security

Workspace Trust stays enabled at the editor default. Trust the starter workspace after reviewing its notebook and project files; the sample contains visible candidate code, and the container executes notebook code in a fresh kernel. The runtime bounds execution time, output size, snapshot size, and artifacts. Compose caps the service at 2 CPUs and 3 GiB of memory. The service is not privileged, receives no Docker socket or host credentials, and binds code-server to localhost on the host. The internal demo API has no authentication and is intended to be called only through an authenticated DRIP session proxy.

Public checks are visible to the candidate and run in the candidate container. This container is not a tamper-proof private grader. DRIP should run secret tests in a separate trusted grading service.

## Troubleshooting

- **Port 8080 is busy:** stop the other Compose project, or edit the published host port in `docker-compose.yml`.
- **Notebook is missing after changing assessment slug:** use a new Compose project name to create an empty workspace volume. Existing workspaces are deliberately not reseeded.
- **Kernel unavailable:** choose `Python (DRIP)` (`drip-python`) and confirm the container is healthy; the kernel uses `/opt/venv/bin/python`.
- **Health returns 503:** run `docker compose exec notebook-workspace curl -i http://127.0.0.1:9090/health` and inspect `failingComponents`; see [docs/API.md](docs/API.md).
- **Unsaved edits were not graded:** save `assessment.ipynb` before submitting; grading reads the file on disk.
- **Results:** each run writes bounded artifacts to the persistent results volume under a run ID.

See [COMPATIBILITY.md](COMPATIBILITY.md), [DEMO_CHECKLIST.md](DEMO_CHECKLIST.md), [docs/INTEGRATION.md](docs/INTEGRATION.md), and [docs/VERIFICATION.md](docs/VERIFICATION.md) for version pins, demo steps, DRIP mapping, and the verified/not-run report.
