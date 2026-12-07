"""Command-line grading entry point; HTTP handlers call the same runner."""

from __future__ import annotations

import argparse
import json
import sys
import time
import uuid
from pathlib import Path
from typing import Any

from runtime.config import MAX_OUTPUT_BYTES, ConfigurationError, load_config
from runtime.notebook_executor import ExecutionFailure, execute_notebook


def _public_result(details: dict[str, Any]) -> dict[str, Any]:
    checks = details["checkResults"]
    passed = sum(1 for item in checks if item["passed"])
    failed = len(checks) - passed
    config = details["config"]
    score = round((passed / len(checks)) * config.assessment.max_score) if checks else 0
    worker_error = details["workerError"]
    output = f"{passed} of {len(checks)} checks passed"
    if worker_error.get("kind") == "execution":
        output += (f"; cell {worker_error.get('cellIndex', 'unknown')} raised "
                   f"{worker_error.get('exception', 'an exception')}: {worker_error.get('message', '')}")
    elif any(item["output"] for item in checks if not item["passed"]):
        message = next(item["output"] for item in checks if not item["passed"] and item["output"])
        output += "; " + message[:1000]
    output = output[:MAX_OUTPUT_BYTES]
    artifacts = list(details["artifacts"])
    response = {
        "success": True,
        "status": "passed" if failed == 0 else "failed",
        "score": score,
        "passed": passed,
        "failed": failed,
        "total": len(checks),
        "output": output,
        "durationMs": details["durationMs"],
        "artifacts": artifacts,
        "runId": details["runId"],
        "checks": checks,
    }
    if worker_error.get("cellIndex") is not None:
        response["failingCellIndex"] = worker_error["cellIndex"]
    return response


def grade(notebook: Path | None = None, *, config=None, run_id: str | None = None) -> dict[str, Any]:
    config = config or load_config()
    details = execute_notebook(config, notebook_path=notebook, run_id=run_id)
    details["config"] = config
    result = _public_result(details)
    result_path = details["runResults"] / "result.json"
    result["artifacts"].append("result.json")
    result_path.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return result


def error_response(code: str, message: str, *, run_id: str | None = None,
                   duration_ms: int = 0, artifacts: list[str] | None = None,
                   failing_cell_index: int | None = None) -> dict[str, Any]:
    response = {
        "success": False,
        "status": "failed",
        "score": 0,
        "passed": 0,
        "failed": 0,
        "total": 0,
        "output": message[:MAX_OUTPUT_BYTES],
        "durationMs": duration_ms,
        "artifacts": artifacts or [],
        "runId": run_id or uuid.uuid4().hex,
        "errorCode": code,
        "message": message[:2000],
    }
    if failing_cell_index is not None:
        response["failingCellIndex"] = failing_cell_index
    return response


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Grade a saved notebook using the local assessment configuration")
    parser.add_argument("--notebook", type=Path, help="local notebook override for testing; API calls cannot override this path")
    args = parser.parse_args(argv)
    started = time.monotonic()
    run_id = uuid.uuid4().hex
    config = None
    try:
        config = load_config()
        response = grade(args.notebook, config=config, run_id=run_id)
        exit_code = 0
    except ExecutionFailure as exc:
        response = error_response(exc.code, str(exc), run_id=run_id,
                                  duration_ms=int((time.monotonic() - started) * 1000),
                                  failing_cell_index=exc.cell_index)
        if exc.executed and exc.executed.is_file():
            response["artifacts"] = ["executed.ipynb"]
        exit_code = 2
    except ConfigurationError as exc:
        text = str(exc)
        code = "WORKSPACE_MISSING" if "workspace is missing" in text else "INVALID_NOTEBOOK"
        response = error_response(code, text, run_id=run_id,
                                  duration_ms=int((time.monotonic() - started) * 1000))
        exit_code = 2
    except Exception as exc:
        response = error_response("CHECKER_FAILED", f"grading failed: {type(exc).__name__}: {exc}",
                                  run_id=run_id, duration_ms=int((time.monotonic() - started) * 1000))
        exit_code = 2
    if config is not None:
        run_results = config.results_dir / run_id
        if run_results.is_dir():
            result_file = run_results / "result.json"
            result_file.write_text(json.dumps(response, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            if "result.json" not in response["artifacts"]:
                response["artifacts"].append("result.json")
                result_file.write_text(json.dumps(response, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            if (run_results / "executed.ipynb").is_file() and "executed.ipynb" not in response["artifacts"]:
                response["artifacts"].append("executed.ipynb")
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
