"""Component readiness checks shared by the API and diagnostics."""

from __future__ import annotations

import sys
import os
from pathlib import Path
from typing import Any

import nbformat
from jupyter_client.kernelspec import KernelSpecManager

from runtime.config import ConfigurationError, RuntimeConfig, load_config


def readiness(config: RuntimeConfig | None = None) -> dict[str, Any]:
    components = {
        "api": True,
        "workspace": False,
        "configured_notebook": False,
        "kernelspec": False,
        "python_environment": False,
        "results": False,
    }
    errors: dict[str, str] = {}
    try:
        config = config or load_config()
        components["workspace"] = config.workspace_dir.is_dir() and os.access(config.workspace_dir, os.W_OK)
        if not components["workspace"]:
            errors["workspace"] = "workspace directory is unavailable"
        else:
            try:
                config.assessment.notebook_path.resolve(strict=True).relative_to(config.workspace_dir.resolve(strict=True))
                notebook = nbformat.read(config.assessment.notebook_path, as_version=4)
                nbformat.validate(notebook)
                spec_meta = notebook.metadata.get("kernelspec", {})
                if (spec_meta.get("name") != config.kernel_name
                        or spec_meta.get("language") != "python"):
                    raise ValueError("notebook kernelspec name or language does not match configuration")
                components["configured_notebook"] = True
            except Exception as exc:
                errors["configured_notebook"] = f"{type(exc).__name__}: {exc}"
        try:
            spec = KernelSpecManager().get_kernel_spec(config.kernel_name)
            components["kernelspec"] = bool(spec.argv and Path(spec.argv[0]).resolve() == Path(sys.executable).resolve())
            if not components["kernelspec"]:
                errors["kernelspec"] = "registered kernel does not use the active Python executable"
            elif components["configured_notebook"]:
                meta = notebook.metadata.get("kernelspec", {})
                if meta.get("display_name") != spec.display_name:
                    components["configured_notebook"] = False
                    errors["configured_notebook"] = "notebook display name does not match the registered kernelspec"
        except Exception as exc:
            errors["kernelspec"] = f"{type(exc).__name__}: {exc}"
        expected_python = Path("/opt/venv/bin/python")
        components["python_environment"] = (
            expected_python.is_file()
            and Path(sys.executable).resolve() == expected_python.resolve()
            and sys.version_info[:2] == (3, 12)
        )
        if not components["python_environment"]:
            errors["python_environment"] = "Python 3.12 in /opt/venv is unavailable or not active"
        components["results"] = config.results_dir.is_dir() and os.access(config.results_dir, os.W_OK)
        if not components["results"]:
            errors["results"] = "results directory is unavailable or not writable"
    except ConfigurationError as exc:
        errors["configured_notebook"] = str(exc)
        workspace = Path(os.environ.get("WORKSPACE_DIR", "/home/coder/project"))
        components["workspace"] = workspace.is_dir() and os.access(workspace, os.W_OK)
        components["python_environment"] = (
            Path("/opt/venv/bin/python").is_file()
            and Path(sys.executable).resolve() == Path("/opt/venv/bin/python").resolve()
            and sys.version_info[:2] == (3, 12)
        )
        results = Path(os.environ.get("RESULTS_DIR", "/home/coder/results"))
        components["results"] = results.is_dir() and os.access(results, os.W_OK)
    failing = [name for name, ready in components.items() if not ready]
    return {"ready": not failing, "components": components,
            "failingComponents": failing, "errors": errors}
