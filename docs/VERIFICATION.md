# Verification report

This report distinguishes checks that ran in a container from checks that still need a person at the browser. Phase 1 editor claims below are based on the project handoff supplied by the user unless explicitly marked as independently verified.

## PRD verification matrix

| ID | Requirement area | Status | Evidence and limits |
| --- | --- | --- | --- |
| G1 | Runtime build and pins | Verified-by-running | Final `docker compose build notebook-workspace` completed. Docker verified both pinned VSIX SHA-256 values. The final image reported code-server 4.146.0, Python 3.12.3, the requested Python/Jupyter extensions, and the `drip-python` kernelspec. The bundled Copilot Chat directory was absent. |
| G2 | Notebook editor experience | Not run | No browser or Computer Use check was performed. The user handoff reports rendered notebook cells, preselected Python kernel, Markdown/table/plot rendering, and save/reopen success; those UI observations were not independently repeated. Use `DEMO_CHECKLIST.md`. |
| G3 | Workspace persistence and seed behavior | Not run end-to-end | Compose declares named `project` and `results` volumes, and the entrypoint seeds only an empty workspace; an empty temporary stats workspace was seeded at supervisor startup. Existing-volume API readiness was verified without a manifest in that volume. Editing a notebook and confirming it survives `docker compose down`/`up` was not run in this turn. |
| G4 | Saved-file grading | Verified-by-running | Sales reference scored 100; wrong no-dedup scored 50; untouched starter scored 0. The stats-analysis reference scored 100 in the same image. Final-image cell timeout returned `CELL_TIMEOUT`, total deadline returned `EXECUTION_TIMEOUT`, output flood returned `OUTPUT_LIMIT`, and the timeout process check printed `orphan_kernel_processes=none`. Phase 2 also exercised a thrown exception and interactive-state-only notebook. |
| G5 | API, safety, and supervision | Verified-by-running, with one limit | `/health` returned ready against the existing named workspace once its disposable results path existed. The safety script rejected traversal, symlink escape, caller path, and caller command, and produced `409 RUN_BUSY` for a concurrent run. Killing the API made the supervisor exit 1 and stop code-server. A signal sent during a still-active worker was not confirmed: the earlier cancellation attempt reached its cell timeout before the container stop signal. |
| G6 | Second template and DRIP handoff | Verified-by-running for template; docs reviewed | `stats-analysis` graded 100/100 through both the CLI and the API in a disposable supervisor container, using the same image and existing pinned packages. `rabittAi.yml`, `docs/INTEGRATION.md`, `README.md`, `COMPATIBILITY.md`, and `DEMO_CHECKLIST.md` were added. A real DRIP host integration, authenticated proxy, WebSocket route, and private grader are future platform work. |

## Commands used for final-image checks

From the repository root in PowerShell:

```powershell
docker compose build notebook-workspace
docker run --rm --entrypoint code-server notebook-workspace:local --list-extensions --show-versions
```

Sales reference, incorrect answer, and starter commands are in `docs/EXECUTION.md`. The stats reference used `ASSESSMENT_SLUG=stats-analysis`, `WORKSPACE_DIR=/opt/templates/stats-analysis`, a read-only `./reference:/reference` mount, and `python -m runtime.grading --notebook /reference/stats-analysis.ipynb`. The API safety script command is in `docs/API.md`.

## Remaining manual checks

- Browser first-open in a fresh profile; confirm rendered cells and `Python (DRIP)` preselection.
- Run All, Markdown/table/chart rendering, interrupt and restart, save/refresh/reopen, and browser-visible results.
- Edit/save, run `docker compose down` and `up`, and confirm the same named workspace volume retains the edit.
- Measure the demo machine's browser/version, host CPU/RAM/free disk, image ID/digest, and image size in `COMPATIBILITY.md`.
- Repeat API shutdown while a long enough worker is confirmed active and verify it leaves no kernel process.
- Validate how the target DRIP platform consumes `rabittAi.yml`; no platform adapter was available in this repository.
