"""Child process that executes a candidate notebook in a new kernel."""

from __future__ import annotations

import argparse
import json
import os
import signal
from pathlib import Path

import nbformat
from nbclient import NotebookClient
from nbclient.exceptions import CellTimeoutError

from runtime.config import (MAX_ARTIFACT_BYTES, MAX_NOTEBOOK_BYTES,
                            MAX_NOTEBOOK_OUTPUT_BYTES, MAX_OUTPUT_BYTES)


class BoundedClient(NotebookClient):
    """Check serialized outputs as messages arrive, not only after execution."""

    def process_message(self, msg, cell, cell_index):
        result = super().process_message(msg, cell, cell_index)
        size = sum(len(json.dumps(output, ensure_ascii=False).encode("utf-8"))
                   for output in cell.get("outputs", []))
        if size > MAX_OUTPUT_BYTES:
            self.output_limit_hit = True
            raise OutputLimitError(f"cell output exceeded {MAX_OUTPUT_BYTES} bytes")
        total = sum(len(json.dumps(output, ensure_ascii=False).encode("utf-8"))
                    for item in self.nb.cells if item.cell_type == "code"
                    for output in item.get("outputs", []))
        if total > MAX_NOTEBOOK_OUTPUT_BYTES:
            self.output_limit_hit = True
            raise OutputLimitError(f"notebook output exceeded {MAX_NOTEBOOK_OUTPUT_BYTES} bytes")
        return result

    async def async_execute_cell(self, cell, cell_index, execution_count=None, store_history=True):
        self.current_cell_index = cell_index
        self.current_cell_started = __import__("time").monotonic()
        try:
            return await super().async_execute_cell(cell, cell_index, execution_count, store_history)
        except BaseException:
            elapsed = __import__("time").monotonic() - self.current_cell_started
            if elapsed >= max(0.5, float(self.timeout or 0) * 0.75):
                self.cell_timeout_hit = True
            raise


class OutputLimitError(RuntimeError):
    pass


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--notebook", required=True)
    parser.add_argument("--cwd", required=True)
    parser.add_argument("--kernel", required=True)
    parser.add_argument("--cell-timeout", type=int, required=True)
    parser.add_argument("--executed", required=True)
    parser.add_argument("--results", required=True)
    args = parser.parse_args()
    path = Path(args.notebook)
    results_dir = Path(args.results)
    executed_path = Path(args.executed)
    notebook = nbformat.read(path, as_version=4)
    for cell in notebook.cells:
        if cell.cell_type == "code":
            cell.outputs = []
            cell.execution_count = None
    seed_cell = nbformat.v4.new_code_cell(
        "import random as _runtime_random\n_runtime_random.seed(0)\n"
        "import numpy as _runtime_numpy\n_runtime_numpy.random.seed(0)"
    )
    first_code = next((i for i, cell in enumerate(notebook.cells) if cell.cell_type == "code"), 0)
    notebook.cells.insert(first_code, seed_cell)

    trusted_source = r'''import json as _json
import pandas as _pd
from pathlib import Path as _Path
import traceback as _traceback

_artifact = {"clean_data": None, "summarize_sales": None, "normalization": None}
def _records(_frame):
    _records = _frame.astype(object).where(_pd.notna(_frame), None).to_dict(orient="records")
    for _row in _records:
        for _key, _value in _row.items():
            if hasattr(_value, "isoformat"):
                _row[_key] = _value.isoformat()[:10]
            elif hasattr(_value, "item"):
                _row[_key] = _value.item()
    return _records
_fixture = _pd.DataFrame([
    {"transaction_id": "tx-1", "date": "2025-01-02", "category": " Books ", "amount": 100.0},
    {"transaction_id": "tx-2", "date": "2025-01-03", "category": "books", "amount": 50.0},
    {"transaction_id": "tx-2", "date": "2025-01-03", "category": "books", "amount": 100.0},
    {"transaction_id": "tx-3", "date": "2025-01-04", "category": "Software", "amount": 200.0},
    {"transaction_id": "tx-4", "date": "2025-01-05", "category": "Books", "amount": None},
])
try:
    _cleaned = clean_data(_fixture.copy())
    _artifact["clean_data"] = {
        "columns": [str(c) for c in _cleaned.columns],
        "dtypes": {str(c): str(t) for c, t in _cleaned.dtypes.items()},
        "rows": _records(_cleaned),
    }
except BaseException as _exc:
    _artifact["clean_data_error"] = type(_exc).__name__ + ": " + str(_exc)[:500]
try:
    _summary = summarize_sales(_cleaned.copy())
    _artifact["summarize_sales"] = _records(_summary)
except BaseException as _exc:
    _artifact["summarize_sales_error"] = type(_exc).__name__ + ": " + str(_exc)[:500]
try:
    _normal_fixture = _pd.DataFrame([
        {"transaction_id": "n1", "date": "2025-02-01", "category": "  sOfTwArE ", "amount": 1.25},
        {"transaction_id": "n2", "date": "2025-02-02", "category": None, "amount": 2.0},
    ])
    _normalized = clean_data(_normal_fixture)
    _artifact["normalization"] = _records(_normalized)
except BaseException as _exc:
    _artifact["normalization_error"] = type(_exc).__name__ + ": " + str(_exc)[:500]
_plot = _Path("results/sales-by-category.png")
try:
    _bytes = _plot.read_bytes()
    _artifact["plot"] = {"exists": True, "validPng": _bytes.startswith(b"\x89PNG\r\n\x1a\n") and len(_bytes) > 24, "bytes": len(_bytes)}
except OSError:
    _artifact["plot"] = {"exists": False, "validPng": False, "bytes": 0}
(_Path(_RESULTS_DIR) / "check_artifacts.json").write_text(_json.dumps(_artifact, allow_nan=False), encoding="utf-8")
'''
    if os.environ.get("ASSESSMENT_SLUG") == "stats-analysis":
        trusted_source = r'''import json as _json
from pathlib import Path as _Path
_values = [1.0, 2.0, 2.0, 5.0]
try:
    _summary = describe_values(_values)
    _summary = {str(k): float(v) if hasattr(v, "__float__") else v for k, v in _summary.items()}
    _plot = _Path("results/distribution.png")
    _plot_info = {"exists": _plot.is_file(), "validPng": False, "bytes": 0}
    if _plot_info["exists"]:
        _bytes = _plot.read_bytes()
        _plot_info.update(validPng=_bytes.startswith(b"\x89PNG\r\n\x1a\n") and len(_bytes) > 24,
                          bytes=len(_bytes))
    _artifact = {"statistics": _summary, "plot": _plot_info}
except BaseException as _exc:
    _artifact = {"statistics_error": type(_exc).__name__ + ": " + str(_exc)[:500],
                 "plot": {"exists": False, "validPng": False, "bytes": 0}}
(_Path(_RESULTS_DIR) / "check_artifacts.json").write_text(_json.dumps(_artifact, allow_nan=False), encoding="utf-8")
'''
    results_dir.mkdir(parents=True, exist_ok=True)
    notebook.cells.append(nbformat.v4.new_code_cell("_RESULTS_DIR = " + repr(str(results_dir))))
    notebook.cells.append(nbformat.v4.new_code_cell(trusted_source))

    client = BoundedClient(notebook, timeout=args.cell_timeout, kernel_name=args.kernel,
                           allow_errors=False, record_timing=False,
                           resources={"metadata": {"path": args.cwd}})

    def stop_kernel_on_signal(signum, _frame):
        manager = getattr(client, "km", None)
        process = getattr(getattr(manager, "provisioner", None), "process", None)
        pid = getattr(process, "pid", None)
        if pid:
            try:
                os.killpg(pid, signal.SIGTERM)
            except (ProcessLookupError, PermissionError):
                pass
        raise SystemExit(128 + signum)

    signal.signal(signal.SIGTERM, stop_kernel_on_signal)
    signal.signal(signal.SIGINT, stop_kernel_on_signal)
    try:
        client.execute(cwd=args.cwd)
    except BaseException as exc:
        kind = "output_limit" if isinstance(exc, OutputLimitError) or getattr(client, "output_limit_hit", False) else (
            "cell_timeout" if isinstance(exc, CellTimeoutError) or getattr(client, "cell_timeout_hit", False) else "kernel_start")
        error = {"kind": kind, "exception": type(exc).__name__, "message": str(exc)[:1000]}
        if kind == "cell_timeout":
            error["cellIndex"] = getattr(client, "current_cell_index", None)
            error["message"] = f"cell exceeded timeout of {args.cell_timeout} seconds"
        for index, cell in enumerate(notebook.cells):
            if cell.cell_type == "code" and any(o.get("output_type") == "error" for o in cell.get("outputs", [])):
                if error["kind"] not in ("cell_timeout", "output_limit"):
                    error["kind"] = "execution"
                    error["cellIndex"] = index
                output = next(o for o in cell.outputs if o.get("output_type") == "error")
                if error["kind"] == "execution":
                    error["exception"] = str(output.get("ename", type(exc).__name__))[:200]
                    error["message"] = str(output.get("evalue", str(exc)))[:1000]
                elif error.get("cellIndex") is None:
                    error["cellIndex"] = index
                break
        (results_dir / "worker-error.json").write_text(json.dumps(error), encoding="utf-8")
    finally:
        serialized = nbformat.writes(notebook).encode("utf-8")
        if len(serialized) > MAX_NOTEBOOK_BYTES + MAX_NOTEBOOK_OUTPUT_BYTES:
            (results_dir / "worker-error.json").write_text(json.dumps({"kind": "output_limit"}), encoding="utf-8")
            for cell in notebook.cells:
                if cell.cell_type == "code":
                    cell.outputs = []
        executed_path.write_text(nbformat.writes(notebook), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
