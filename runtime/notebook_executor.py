"""Fresh-kernel execution of a saved notebook with bounded artifacts."""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import nbformat
from jupyter_client.kernelspec import KernelSpecManager

from runtime.config import (MAX_ARTIFACT_BYTES, MAX_NOTEBOOK_BYTES,
                            MAX_NOTEBOOK_OUTPUT_BYTES, MAX_OUTPUT_BYTES, MAX_RESULTS_BYTES,
                            MAX_WORKSPACE_BYTES, ConfigurationError,
                            RuntimeConfig, check_tree_size, confined_path)


_ACTIVE_LOCK = __import__("threading").Lock()
_ACTIVE_WORKERS: dict[int, subprocess.Popen] = {}


def cancel_active_workers(grace_seconds: float = 3.0) -> None:
    """Stop every fresh-kernel worker during API/container shutdown."""
    with _ACTIVE_LOCK:
        workers = list(_ACTIVE_WORKERS.values())
    for worker in workers:
        if worker.poll() is not None:
            continue
        try:
            os.killpg(worker.pid, signal.SIGTERM)
        except ProcessLookupError:
            continue
    deadline = time.monotonic() + grace_seconds
    while time.monotonic() < deadline and any(w.poll() is None for w in workers):
        time.sleep(0.05)
    for worker in workers:
        if worker.poll() is None:
            try:
                os.killpg(worker.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass


class ExecutionFailure(RuntimeError):
    def __init__(self, code: str, message: str, *, cell_index: int | None = None,
                 executed: Path | None = None):
        super().__init__(message)
        self.code = code
        self.cell_index = cell_index
        self.executed = executed


def _copy_snapshot(workspace: Path, template: Path, target: Path, notebook_rel: str,
                   working_rel: str, tests_directory: Path) -> None:
    """Copy only the saved notebook and read-only assessment inputs."""
    notebook = workspace.joinpath(*Path(notebook_rel).parts)
    if not notebook.is_file() or notebook.is_symlink():
        raise ConfigurationError("configured notebook is missing or a symlink")
    notebook_target = target.joinpath(*Path(notebook_rel).parts)
    notebook_target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(notebook, notebook_target)
    shutil.copy2(template / "notebook-assessment.json", target / "notebook-assessment.json")
    working_target = target if working_rel == "." else target.joinpath(*Path(working_rel).parts)
    working_target.mkdir(parents=True, exist_ok=True)
    copied_bytes = notebook.stat().st_size + (template / "notebook-assessment.json").stat().st_size
    for source, destination in ((template / "data", working_target / "data"),
                                (tests_directory, target / "tests")):
        if source.is_symlink() or not source.is_dir():
            raise ConfigurationError(f"assessment input directory is missing or a symlink: {source.name}")
        for child in source.rglob("*"):
            if child.is_symlink():
                raise ConfigurationError(f"assessment input contains a symlink: {child.name}")
            if child.is_file():
                copied_bytes += child.stat().st_size
                if copied_bytes > MAX_WORKSPACE_BYTES:
                    raise ConfigurationError("snapshot inputs exceed the size limit")
        shutil.copytree(source, destination, ignore=shutil.ignore_patterns("__pycache__", ".ipynb_checkpoints", ".git"))


def _write_bounded(source: Path, target: Path, limit: int) -> None:
    if not source.is_file():
        raise ExecutionFailure("CHECKER_FAILED", f"expected artifact is missing: {source.name}")
    size = source.stat().st_size
    if size > limit:
        raise ExecutionFailure("OUTPUT_LIMIT", f"{source.name} exceeded {limit} bytes")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)


def execute_notebook(config: RuntimeConfig, *, notebook_path: Path | None = None,
                     run_id: str | None = None) -> dict[str, Any]:
    run_id = run_id or uuid.uuid4().hex
    workspace = config.workspace_dir.resolve(strict=True)
    notebook = notebook_path or config.assessment.notebook_path
    try:
        notebook_real = notebook.resolve(strict=True)
        try:
            notebook_rel = notebook_real.relative_to(workspace).as_posix()
        except ValueError:
            # The local-only CLI can try a reference file; HTTP callers never supply this path.
            notebook_rel = config.assessment.notebook_relative_path
    except (OSError, ValueError) as exc:
        raise ExecutionFailure("INVALID_NOTEBOOK", "notebook is not a readable saved file") from exc
    if not notebook_real.is_file() or notebook_real.stat().st_size > MAX_NOTEBOOK_BYTES:
        raise ExecutionFailure("INVALID_NOTEBOOK", "notebook is missing or exceeds the size limit")
    try:
        candidate = nbformat.read(notebook_real, as_version=4)
        nbformat.validate(candidate)
    except Exception as exc:
        raise ExecutionFailure("INVALID_NOTEBOOK", f"notebook is invalid: {type(exc).__name__}: {exc}") from exc
    kernelspec = candidate.metadata.get("kernelspec", {})
    if (kernelspec.get("name") != config.kernel_name
            or kernelspec.get("language") != "python"):
        raise ExecutionFailure("INVALID_NOTEBOOK", "notebook kernelspec does not match configured Python kernel")
    try:
        registered = KernelSpecManager().get_kernel_spec(config.kernel_name)
    except Exception as exc:
        raise ExecutionFailure("KERNEL_START_FAILED", f"registered kernelspec is unavailable: {config.kernel_name}") from exc
    if kernelspec.get("display_name") != registered.display_name:
        raise ExecutionFailure("INVALID_NOTEBOOK", "notebook kernelspec display name does not match registered kernelspec")
    if not registered.argv or Path(registered.argv[0]).resolve() != Path(sys.executable).resolve():
        raise ExecutionFailure("KERNEL_START_FAILED", "registered kernelspec does not use the active Python environment")
    try:
        check_tree_size(workspace, max_bytes=MAX_WORKSPACE_BYTES)
    except ConfigurationError as exc:
        raise ExecutionFailure("WORKSPACE_MISSING", str(exc)) from exc
    config.results_dir.mkdir(parents=True, exist_ok=True)
    if not config.results_dir.is_dir():
        raise ExecutionFailure("WORKSPACE_MISSING", "results directory is unavailable")
    run_results = config.results_dir / run_id
    run_results.mkdir(parents=True, exist_ok=False)
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="notebook-run-") as temp:
        snapshot = Path(temp) / "workspace"
        snapshot.mkdir()
        try:
            _copy_snapshot(workspace, config.template_dir, snapshot,
                           config.assessment.notebook_relative_path,
                           config.assessment.working_relative_path,
                           config.assessment.tests_directory)
            snapshot_notebook = snapshot / notebook_rel
            if not snapshot_notebook.exists():
                shutil.copy2(notebook_real, snapshot_notebook)
            elif notebook_real != config.assessment.notebook_path.resolve(strict=True):
                shutil.copy2(notebook_real, snapshot_notebook)
            working = snapshot / config.assessment.working_relative_path
            if not working.is_dir():
                raise ExecutionFailure("WORKSPACE_MISSING", "configured working directory is unavailable")
            temp_results = Path(temp) / "results"
            temp_results.mkdir()
            executed_temp = Path(temp) / "executed.ipynb"
            error_temp = temp_results / "worker-error.json"
            log_path = Path(temp) / "worker.log"
            runtime_root = Path(__file__).resolve().parent.parent
            env = {
                "PATH": os.environ.get("PATH", "/opt/venv/bin:/usr/bin:/bin"),
                "HOME": str(Path(temp) / "home"),
                "PYTHONPATH": str(runtime_root),
                "JUPYTER_PATH": os.environ.get("JUPYTER_PATH", ""),
                "MPLBACKEND": "Agg",
                "PYTHONUNBUFFERED": "1",
                "_RESULTS_DIR": str(temp_results),
                "ASSESSMENT_SLUG": config.assessment_slug,
            }
            Path(env["HOME"]).mkdir()
            command = [sys.executable, "-m", "runtime.notebook_worker", "--notebook", str(snapshot_notebook),
                       "--cwd", str(working), "--kernel", config.kernel_name,
                       "--cell-timeout", str(config.cell_timeout_seconds),
                       "--executed", str(executed_temp), "--results", str(temp_results)]
            with log_path.open("wb") as log:
                try:
                    process = subprocess.Popen(command, cwd=runtime_root, env=env, stdout=log,
                                               stderr=subprocess.STDOUT, start_new_session=True)
                except OSError as exc:
                    raise ExecutionFailure("KERNEL_START_FAILED", f"could not start notebook worker: {exc}") from exc
                with _ACTIVE_LOCK:
                    _ACTIVE_WORKERS[process.pid] = process
                try:
                    try:
                        process.wait(timeout=config.execution_timeout_seconds)
                    except subprocess.TimeoutExpired as exc:
                        try:
                            os.killpg(process.pid, signal.SIGTERM)
                        except ProcessLookupError:
                            pass
                        try:
                            process.wait(timeout=3)
                        except subprocess.TimeoutExpired:
                            try:
                                os.killpg(process.pid, signal.SIGKILL)
                            except ProcessLookupError:
                                pass
                            process.wait(timeout=3)
                        if executed_temp.is_file():
                            _write_bounded(executed_temp, run_results / "executed.ipynb",
                                           MAX_NOTEBOOK_BYTES + MAX_NOTEBOOK_OUTPUT_BYTES)
                        raise ExecutionFailure("EXECUTION_TIMEOUT", "notebook exceeded the total execution deadline",
                                                executed=run_results / "executed.ipynb") from exc
                finally:
                    with _ACTIVE_LOCK:
                        _ACTIVE_WORKERS.pop(process.pid, None)
            if log_path.stat().st_size > MAX_OUTPUT_BYTES:
                raise ExecutionFailure("OUTPUT_LIMIT", "notebook worker log exceeded the output limit",
                                        executed=executed_temp)
            if executed_temp.exists():
                if executed_temp.stat().st_size > MAX_NOTEBOOK_BYTES + MAX_NOTEBOOK_OUTPUT_BYTES:
                    raise ExecutionFailure("OUTPUT_LIMIT", "executed notebook exceeds the bounded size", executed=executed_temp)
                _write_bounded(executed_temp, run_results / "executed.ipynb",
                               MAX_NOTEBOOK_BYTES + MAX_NOTEBOOK_OUTPUT_BYTES)
            worker_error = {}
            if error_temp.exists():
                worker_error = json.loads(error_temp.read_text(encoding="utf-8"))
            if worker_error.get("kind") == "output_limit":
                raise ExecutionFailure("OUTPUT_LIMIT", "a notebook cell exceeded the output limit",
                                        executed=run_results / "executed.ipynb")
            if worker_error.get("kind") == "cell_timeout":
                raise ExecutionFailure("CELL_TIMEOUT", worker_error.get("message", "cell timed out"),
                                        cell_index=worker_error.get("cellIndex"), executed=run_results / "executed.ipynb")
            if worker_error.get("kind") == "kernel_start":
                raise ExecutionFailure("KERNEL_START_FAILED", worker_error.get("message", "kernel failed to start"),
                                        executed=run_results / "executed.ipynb")
            if worker_error.get("kind") == "execution":
                # Candidate exceptions are a completed grading result with zero score.
                worker_error["workerLog"] = log_path.read_text(encoding="utf-8", errors="replace")[-2000:]
            if process.returncode not in (0, None) and not worker_error:
                raise ExecutionFailure("CHECKER_FAILED", "notebook worker exited without a result", executed=executed_temp)
            if not executed_temp.exists():
                raise ExecutionFailure("CHECKER_FAILED", "notebook worker did not save executed.ipynb")
            artifacts = ["executed.ipynb"]
            check_path = temp_results / "check_artifacts.json"
            if check_path.exists():
                _write_bounded(check_path, run_results / "check_artifacts.json", MAX_ARTIFACT_BYTES)
                artifacts.append("check_artifacts.json")
            plot_name = "distribution.png" if config.assessment_slug == "stats-analysis" else "sales-by-category.png"
            plot_path = working / "results" / plot_name
            if plot_path.exists():
                _write_bounded(plot_path, run_results / plot_name, MAX_ARTIFACT_BYTES)
                artifacts.append(plot_name)
            if sum(p.stat().st_size for p in run_results.rglob("*") if p.is_file()) > MAX_RESULTS_BYTES:
                raise ExecutionFailure("OUTPUT_LIMIT", "result artifacts exceed the per-run size limit",
                                        executed=run_results / "executed.ipynb")
            if worker_error.get("kind") == "execution":
                worker_error["cellIndex"] = worker_error.get("cellIndex")
            check_results = []
            if not worker_error:
                if not check_path.is_file():
                    raise ExecutionFailure("CHECKER_FAILED", "trusted check artifacts were not produced", executed=executed_temp)
                junit_path = Path(temp) / "pytest-results.xml"
                pytest_env = dict(env)
                pytest_env["CHECK_ARTIFACTS_PATH"] = str(check_path)
                test_command = [sys.executable, "-m", "pytest", "tests", "-q", f"--junitxml={junit_path}"]
                try:
                    test_run = subprocess.run(test_command, cwd=snapshot, env=pytest_env,
                                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                              timeout=20, start_new_session=True, check=False)
                except subprocess.TimeoutExpired as exc:
                    raise ExecutionFailure("CHECKER_FAILED", "pytest exceeded its deadline", executed=executed_temp) from exc
                test_output = (test_run.stdout or b"")[:MAX_OUTPUT_BYTES].decode("utf-8", errors="replace")
                if test_run.returncode not in (0, 1) or not junit_path.is_file():
                    raise ExecutionFailure("CHECKER_FAILED", "pytest could not produce check results: " + test_output[-1000:],
                                           executed=executed_temp)
                try:
                    suite = ET.parse(junit_path).getroot()
                    for case in suite.iter("testcase"):
                        failure = case.find("failure") is not None or case.find("error") is not None or case.find("skipped") is not None
                        check_results.append({"name": case.attrib.get("name", "check"), "passed": not failure,
                                              "output": ((case.findtext("failure") or case.findtext("error") or "")[:500])})
                except ET.ParseError as exc:
                    raise ExecutionFailure("CHECKER_FAILED", "pytest results were not valid XML", executed=executed_temp) from exc
                if not check_results:
                    raise ExecutionFailure("CHECKER_FAILED", "pytest reported no completed checks", executed=executed_temp)
                if test_output:
                    (run_results / "pytest-output.txt").write_text(test_output[-MAX_OUTPUT_BYTES:], encoding="utf-8")
                    artifacts.append("pytest-output.txt")
            else:
                check_results = [{"name": n, "passed": False, "output": "not run because notebook execution stopped"}
                                 for n in ("clean_data_removes_missing_and_duplicates", "clean_data_normalizes_categories",
                                           "summarize_sales_totals_rounds_and_orders", "plot_is_valid_png")]
            return {"runId": run_id, "runResults": run_results, "artifacts": artifacts,
                    "workerError": worker_error, "durationMs": int((time.monotonic() - start) * 1000),
                    "checkArtifacts": run_results / "check_artifacts.json" if check_path.exists() else None,
                    "checkResults": check_results}
        except ExecutionFailure:
            raise
