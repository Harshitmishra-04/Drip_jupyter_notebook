"""Integration checks for the internal API; run in a disposable container."""

import json
import os
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import nbformat

from runtime.config import ConfigurationError, confined_path


BASE = "http://127.0.0.1:9090"


def post(payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    request = urllib.request.Request(BASE + "/api/submit", data=data, method="POST",
                                     headers={"Content-Type": "application/json"})
    try:
        response = urllib.request.urlopen(request, timeout=40)
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())
    with response:
        return response.status, json.loads(response.read())


def expect_rejected(payload):
    status, response = post(payload)
    assert status == 400 and response.get("errorCode") == "INVALID_NOTEBOOK", (status, response)


def main():
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(BASE + "/health", timeout=2) as response:
                if response.status == 200:
                    break
        except (OSError, urllib.error.HTTPError):
            time.sleep(0.25)
    else:
        raise AssertionError("API did not become ready")
    expect_rejected({"path": "/etc/passwd"})
    expect_rejected({"command": "id"})
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp) / "root"
        root.mkdir()
        try:
            confined_path(root, "../outside", "test path")
        except ConfigurationError:
            pass
        else:
            raise AssertionError("path traversal was accepted")
        outside = Path(temp) / "outside.txt"
        outside.write_text("outside", encoding="utf-8")
        (root / "escape").symlink_to(outside)
        try:
            confined_path(root, "escape", "test symlink")
        except ConfigurationError:
            pass
        else:
            raise AssertionError("symlink escape was accepted")

    workspace = Path(os.environ["WORKSPACE_DIR"])
    notebook_path = workspace / "assessment.ipynb"
    notebook = nbformat.v4.new_notebook(
        cells=[nbformat.v4.new_code_cell("import time; time.sleep(12)")],
        metadata={"kernelspec": {"display_name": "Python (DRIP)",
                                 "language": "python", "name": "drip-python"}},
    )
    nbformat.write(notebook, notebook_path)
    first_result = {}

    def first_request():
        first_result["value"] = post()

    worker = threading.Thread(target=first_request, daemon=True)
    worker.start()
    time.sleep(0.5)
    status, response = post()
    assert status == 409 and response.get("errorCode") == "RUN_BUSY", (status, response)
    worker.join(timeout=35)
    assert not worker.is_alive(), "first grading request did not finish"
    status, response = first_result["value"]
    assert status == 200 and response.get("success") is True, (status, response)
    print("path_traversal=rejected")
    print("symlink_escape=rejected")
    print("caller_path=rejected")
    print("caller_command=rejected")
    print("concurrent_submit=409_RUN_BUSY")


if __name__ == "__main__":
    main()
