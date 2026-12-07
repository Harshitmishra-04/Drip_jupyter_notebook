"""Container-local notebook grading API."""

from __future__ import annotations

import json
import logging
import os
import re
import signal
import time
import uuid
from pathlib import Path
from threading import Lock
from typing import Any

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from runtime.config import ConfigurationError, RuntimeConfig, load_config
from runtime.grading import error_response, grade
from runtime.health import readiness
from runtime.notebook_executor import ExecutionFailure, cancel_active_workers


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("notebook-workspace.api")
app = FastAPI(title="Notebook Workspace Runtime", docs_url=None, redoc_url=None, openapi_url=None)
_run_lock = Lock()
_request_id_re = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")


def _request_id(request: Request) -> str:
    value = request.headers.get("x-request-id", "")
    return value if _request_id_re.fullmatch(value) else uuid.uuid4().hex


def _error(code: str, message: str, status: int, request_id: str) -> JSONResponse:
    body = error_response(code, message)
    body["requestId"] = request_id
    return JSONResponse(body, status_code=status, headers={"X-Request-ID": request_id})


@app.get("/health")
async def health() -> JSONResponse:
    report = readiness()
    status = 200 if report["ready"] else 503
    return JSONResponse({"status": "ready" if report["ready"] else "not_ready", **report}, status_code=status)


async def _run(request: Request, operation: str) -> JSONResponse:
    request_id = _request_id(request)
    started = time.monotonic()
    if request.query_params:
        return _error("INVALID_NOTEBOOK", "query parameters are not accepted", 400, request_id)
    content_length = request.headers.get("content-length")
    try:
        if content_length is not None and int(content_length) > 4096:
            return _error("INVALID_NOTEBOOK", "request body exceeds 4096 bytes", 400, request_id)
        collected = bytearray()
        async for chunk in request.stream():
            collected.extend(chunk)
            if len(collected) > 4096:
                return _error("INVALID_NOTEBOOK", "request body exceeds 4096 bytes", 400, request_id)
        body = bytes(collected)
    except Exception:
        return _error("INVALID_NOTEBOOK", "could not read request body", 400, request_id)
    if body:
        try:
            payload = json.loads(body)
        except (UnicodeDecodeError, json.JSONDecodeError):
            return _error("INVALID_NOTEBOOK", "request body must be an empty object or omitted", 400, request_id)
        if not isinstance(payload, dict) or payload:
            if isinstance(payload, dict) and ("path" in payload or "command" in payload):
                return _error("INVALID_NOTEBOOK", "caller-supplied paths and commands are not accepted", 400, request_id)
            return _error("INVALID_NOTEBOOK", "request body must be an empty object or omitted", 400, request_id)
    if not _run_lock.acquire(blocking=False):
        response = _error("RUN_BUSY", "another grading run is active", 409, request_id)
        logger.info("requestId=%s operation=%s status=busy durationMs=%s", request_id, operation,
                    int((time.monotonic() - started) * 1000))
        return response
    run_id = uuid.uuid4().hex
    status_code = 200
    try:
        config: RuntimeConfig = await run_in_threadpool(load_config)
        result = await run_in_threadpool(grade, None, config=config, run_id=run_id)
        result["requestId"] = request_id
        result["durationMs"] = int((time.monotonic() - started) * 1000)
        response = JSONResponse(result, status_code=200, headers={"X-Request-ID": request_id})
    except ConfigurationError as exc:
        status_code = 400
        response = _error("INVALID_NOTEBOOK", str(exc), status_code, request_id)
    except ExecutionFailure as exc:
        status_code = 504 if exc.code in ("CELL_TIMEOUT", "EXECUTION_TIMEOUT") else (
            400 if exc.code == "INVALID_NOTEBOOK" else 500)
        body_result: dict[str, Any] = error_response(exc.code, str(exc), run_id=run_id,
                                                     duration_ms=int((time.monotonic() - started) * 1000),
                                                     failing_cell_index=exc.cell_index)
        body_result["requestId"] = request_id
        if exc.executed is not None and exc.executed.is_file():
            body_result["artifacts"] = ["executed.ipynb"]
        results_dir = Path(os.environ.get("RESULTS_DIR", "/home/coder/results"))
        result_path = results_dir / run_id / "result.json"
        try:
            result_path.parent.mkdir(parents=True, exist_ok=True)
            result_path.write_text(json.dumps(body_result, separators=(",", ":")), encoding="utf-8")
            body_result["artifacts"].append("result.json")
            result_path.write_text(json.dumps(body_result, separators=(",", ":")), encoding="utf-8")
        except OSError:
            logger.exception("could not persist failed result runId=%s", run_id)
        response = JSONResponse(body_result, status_code=status_code, headers={"X-Request-ID": request_id})
    except Exception as exc:
        logger.exception("grading operation failed requestId=%s", request_id)
        status_code = 500
        response = _error("CHECKER_FAILED", f"grading failed: {type(exc).__name__}: {exc}", status_code, request_id)
    finally:
        _run_lock.release()
        logger.info("requestId=%s runId=%s operation=%s httpStatus=%s durationMs=%s",
                    request_id, run_id, operation, status_code, int((time.monotonic() - started) * 1000))
    return response


@app.post("/api/run-tests")
async def run_tests(request: Request) -> JSONResponse:
    return await _run(request, "run-tests")


@app.post("/api/submit")
async def submit(request: Request) -> JSONResponse:
    return await _run(request, "submit")


@app.post("/api/grade")
async def grade_alias(request: Request) -> JSONResponse:
    return await _run(request, "grade")


def _stop(signum, _frame):
    logger.info("received signal=%s; stopping active notebook workers", signum)
    cancel_active_workers()
    raise SystemExit(128 + signum)


def main() -> None:
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    class ManagedServer(uvicorn.Server):
        def install_signal_handlers(self):
            # Keep the parent process handler above so it can kill worker process groups.
            return None

    server = ManagedServer(uvicorn.Config(app, host="0.0.0.0", port=9090,
                                          log_level="info", timeout_graceful_shutdown=5))
    server.run()


if __name__ == "__main__":
    main()
