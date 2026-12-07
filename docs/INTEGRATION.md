# DRIP integration handoff

This repository delivers a container image and a local Compose example. The API and editor are intended to run as one candidate session. The API listens on container port 9090 and is not published to the host; the editor listens on 8080 and the sample Compose file publishes it only on `127.0.0.1`. A production DRIP deployment still needs to provide session authentication, routing, lifecycle management, and trusted private grading.

## Mapping to the DRIP assessment model

| DRIP field | Notebook Workspace value | Notes |
| --- | --- | --- |
| `assessmentType` | `notebook` | Matches `configuration.assessment_type` in `rabittAi.yml`. |
| `runtime` | `python` | Python 3.12.3 in `/opt/venv`; kernel `drip-python` / `Python (DRIP)`. |
| `runtimeImage` | `notebook-workspace:local` | Publish and pin an immutable registry digest for deployment. |
| `previewEnabled` | `false` | The candidate works in the code-server notebook editor. |
| `ide_setup.default_open_files` | `/home/coder/project/assessment.ipynb`, then `/home/coder/project/README.md` | This corresponds to `configuration.ide_config.default_open_files` in the sample config. |
| `ide_setup.test_command` | `POST /api/run-tests` | The fixed public grading operation. |
| Submit | `POST /api/submit` (or `/api/grade`) | Executes the configured saved notebook and returns the public score. |
| `scoring.output_files` | `result.json`, `executed.ipynb` | Additional bounded artifacts may include `check_artifacts.json`, `pytest-output.txt`, and the chart. |

The `notebook-assessment.json` manifest chooses the template slug, notebook path, working directory, kernel, execution limits, fixed pytest command, and maximum score. Its paths are relative and checked against traversal and symlink escapes. Requests do not choose a path or command.

## Sample candidate-session lifecycle

1. DRIP creates a unique candidate/session identity and allocates separate persistent workspace and results volumes.
2. DRIP starts `notebook-workspace:local` with `ASSESSMENT_SLUG`, `WORKSPACE_DIR`, `RESULTS_DIR`, `KERNEL_NAME`, `CELL_TIMEOUT_SECONDS`, and `EXECUTION_TIMEOUT_SECONDS`. Mount the selected template directory at `/opt/templates/<slug>` read-only. The template volume includes the manifest, starter notebook, data, and public tests.
3. Mount the candidate workspace at `/home/coder/project` and result volume at `/home/coder/results`. A fresh workspace is seeded from the template once; a non-empty workspace is never overwritten. Use an independent workspace volume when the candidate changes assessment slug.
4. Put code-server behind DRIP's authenticated session proxy. The proxy must support WebSocket upgrade and forward the editor's HTTP traffic. Keep container port 9090 private to the session network; do not publish it to the public host.
5. Poll `GET /health` from the private network. It returns 200 only when the API, configured notebook, workspace, kernelspec, Python runtime, and results directory are ready; otherwise inspect `failingComponents`.
6. Send `POST /api/run-tests` for the candidate test action and `POST /api/submit` for submission. Include an `X-Request-ID` and retain returned request/run IDs for logs and support. Send an empty body or `{}`; the API rejects caller-selected paths and commands.
7. Collect `result.json` and `executed.ipynb` from the results volume under the returned run ID. Treat the public score and tests as candidate-visible feedback only.
8. Stop the container when the session ends. Keep workspace/results volumes according to DRIP retention policy; delete them only when the session data is intentionally purged.

## Operational limits and security boundary

The local Compose example caps the service at 2 CPUs and 3 GiB RAM, and the executor bounds wall time, notebook output, snapshots, artifacts, request-body size, and concurrent runs. The image is not privileged and receives no Docker socket or host credentials. The local editor is published on loopback. A DRIP deployment must preserve these properties and add its own session authentication and network policy.

Candidate notebook code runs inside the candidate container. Public tests and runtime files are inspectable by that candidate, so the image is not tamper-proof and must not hold private grader tests, secrets, or privileged credentials. DRIP must send private tests to a separate trusted grading service that receives only the required candidate artifacts.

## Delivered here and DRIP work still required

**Delivered by this repository:** pinned code-server/Python/Jupyter runtime; bundled Copilot Chat extension removed because its verified extension manifest had no single global disable setting; sales-analysis and stats-analysis templates; persistent workspace/results volumes in Compose; notebook kernel registration; saved-file fresh-kernel executor; bounded public checks/results; internal readiness and grading API; process supervision; local integration and safety scripts; configuration and handoff docs.

**DRIP platform work:** build and publish the image to an approved registry and pin its immutable digest; create and authenticate candidate sessions; provision and isolate volumes; proxy code-server with WebSocket support; call health/test/submit endpoints on the private network; securely collect and retain run artifacts; enforce tenant/resource/network policy; and run secret tests in a separate trusted grader. The sample `rabittAi.yml` is a handoff configuration, not a production DRIP adapter implementation.
