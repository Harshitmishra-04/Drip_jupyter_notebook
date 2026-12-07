# Demo recording checklist

Use a fresh browser profile for the first visit and record the browser/version and machine details in `COMPATIBILITY.md`. The runtime/API checks below are automated in this repository; editor interaction and visual rendering are manual checks.

1. Run `docker compose build`, then `docker compose up -d`; show `docker compose ps` and `/health` returning ready.
2. Open `http://127.0.0.1:8080`. Show `assessment.ipynb` rendered as notebook cells and verify `Python (DRIP)` is already selected.
3. Run each cell in order. Show rendered Markdown, the pandas table, and the Matplotlib plot.
4. Save the notebook, refresh the browser, and reopen it. Confirm the cells remain rendered and saved changes persist.
5. Restart the kernel from the notebook UI, confirm the kernel is available, then use **Run All** and show the outputs reappear.
6. Start a long-running cell, use **Interrupt**, then use **Restart Kernel**. Confirm the UI recovers and a later cell runs.
7. Stop and start the Compose project with `docker compose down` and `docker compose up -d`; show the saved notebook remains in the named workspace volume.
8. In another terminal, run the CLI reference and wrong-answer commands from `docs/EXECUTION.md`. Show reference score 100 and the no-dedup solution below 100.
9. Run the sleeping-cell and output-flood fixture commands from `docs/EXECUTION.md`; show the timeout/output-limit codes and the orphan-process check result.
10. For the API demo, start Compose and follow the internal curl commands in `docs/API.md` or `scripts/verify-api-safety.py`. Show readiness, successful/failed grades, 400 for caller-supplied command/path, and 409 during an active run.
11. Stop the sales project. Start the second template under project name `notebook-stats` using the exact commands in the root README. Show its notebook, table, and chart, then stop it and confirm its named volume remains.
12. Record any browser-dependent result, image ID/size, browser version, and host specs in `COMPATIBILITY.md`; do not present unchecked items as verified.
