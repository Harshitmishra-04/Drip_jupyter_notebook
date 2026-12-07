# Internal runtime API

The container API listens on port `9090`. Compose exposes it only to other containers on the Compose network; it is not published to the host. Production DRIP should call it through its authenticated session proxy. The local examples below execute `curl` inside the container because 9090 is intentionally internal.

## Endpoints

| Method and path | Behavior |
| --- | --- |
| `GET /health` | Returns 200 only when the API, writable workspace/results directories, configured saved notebook, registered `KERNEL_NAME` kernelspec, and active Python 3.12 environment are ready. Otherwise returns 503 with `failingComponents` and component details. |
| `POST /api/run-tests` | Executes the configured saved notebook in a fresh kernel and runs its public checks. |
| `POST /api/submit` | Takes a fresh snapshot, executes, grades, and stores the bounded result artifacts. |
| `POST /api/grade` | Alias of `/api/submit`. |

POST requests omit the body or send `{}`. Caller-supplied notebook paths, shell commands, query parameters, and other request fields are rejected. The runtime always uses the assessment manifest from the selected read-only template and the saved notebook path configured there. An `X-Request-ID` header may be supplied; invalid or absent IDs are replaced with a generated ID. The ID is returned in the response header and body and included in service logs with run ID and duration.

## Example calls

```powershell
docker compose exec notebook-workspace curl -sS http://127.0.0.1:9090/health
docker compose exec notebook-workspace curl -sS -X POST http://127.0.0.1:9090/api/run-tests -H 'Content-Type: application/json' -H 'X-Request-ID: review-run-01' -d '{}'
docker compose exec notebook-workspace curl -sS -X POST http://127.0.0.1:9090/api/submit -H 'Content-Type: application/json' -d '{}'
docker compose exec notebook-workspace curl -sS -X POST http://127.0.0.1:9090/api/grade
```

For a ready runtime, `/health` returns a component map similar to:

```json
{
  "status": "ready",
  "ready": true,
  "components": {
    "api": true,
    "workspace": true,
    "configured_notebook": true,
    "kernelspec": true,
    "python_environment": true,
    "results": true
  },
  "failingComponents": [],
  "errors": {}
}
```

A completed grading operation always reports `success: true`; a completed but incorrect answer reports `status: "failed"` and a score below the maximum. A successful response includes `score`, `passed`, `failed`, `total`, `output`, `durationMs`, `artifacts`, `runId`, `requestId`, and the individual public checks. `executed.ipynb`, `check_artifacts.json`, `result.json`, and a valid plot are stored under `RESULTS_DIR/<runId>/` when produced.

Failures return `success: false`, `errorCode`, and `message`. HTTP mapping:

| Status | Meaning |
| --- | --- |
| 400 | Invalid configuration or invalid saved notebook. |
| 409 | Another grading run is active (`RUN_BUSY`). |
| 500 | Kernel, checker, output, or other runtime failure. |
| 504 | Per-cell or whole-notebook timeout (`CELL_TIMEOUT`, `EXECUTION_TIMEOUT`). |
| 503 | `/health` reports one or more unavailable components. |

## Limits and boundaries

- Cell output is limited to 1 MiB per cell and 5 MiB total notebook output. The saved notebook is limited to 5 MiB and snapshot inputs to 50 MiB. Each artifact is individually bounded; the executed notebook and each image/artifact are capped before copying into the results volume. Request bodies are limited to 4 KiB.
- The assessment sets a 30 second per-cell deadline and 90 second total deadline by default. Operator environment values may lower either deadline.
- One grading operation runs at a time; concurrent submissions receive 409. `/health` remains available while a run executes.
- The API does not execute a command supplied by a caller. `testCommand` is validated against the fixed public pytest invocation.
- This API is an internal demonstration endpoint, not an authentication layer or tamper-proof private grader. Production isolation, authentication, per-candidate rate limits, and private checks belong in the DRIP host platform and a separate trusted grader.

## Disposable safety check

The following PowerShell commands create a temporary container and temporary workspace. The script checks traversal and symlink escapes, rejects request bodies that supply a path or command, and confirms a concurrent submit gets `409 RUN_BUSY`. The separate output-flood fixture is covered by the CLI checks in `docs/EXECUTION.md`.

```powershell
docker compose run -d --name notebook-safety-check --no-deps `
  -e WORKSPACE_DIR=/tmp/notebook-safety-workspace `
  -e RESULTS_DIR=/tmp/notebook-safety-results `
  --volume ./scripts:/opt/safety-scripts:ro `
  notebook-workspace
docker exec notebook-safety-check /opt/venv/bin/python /opt/safety-scripts/verify-api-safety.py
docker rm -f notebook-safety-check
```

Expected final lines are `path_traversal=rejected`, `symlink_escape=rejected`, `caller_path=rejected`, `caller_command=rejected`, and `concurrent_submit=409_RUN_BUSY`.
