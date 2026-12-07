"""Validated runtime configuration and confined assessment paths."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any


class ConfigurationError(ValueError):
    pass


SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
MAX_NOTEBOOK_BYTES = 5 * 1024 * 1024
MAX_WORKSPACE_BYTES = 50 * 1024 * 1024
MAX_RESULTS_BYTES = 20 * 1024 * 1024
MAX_OUTPUT_BYTES = 1 * 1024 * 1024
MAX_NOTEBOOK_OUTPUT_BYTES = 5 * 1024 * 1024
MAX_ARTIFACT_BYTES = 5 * 1024 * 1024


@dataclass(frozen=True)
class AssessmentConfig:
    slug: str
    notebook_path: Path
    notebook_relative_path: str
    kernel_name: str
    working_directory: Path
    working_relative_path: str
    cell_timeout_seconds: int
    execution_timeout_seconds: int
    test_command: str
    max_score: int
    tests_directory: Path


@dataclass(frozen=True)
class RuntimeConfig:
    assessment_slug: str
    workspace_dir: Path
    results_dir: Path
    template_dir: Path
    kernel_name: str
    cell_timeout_seconds: int
    execution_timeout_seconds: int
    assessment: AssessmentConfig


def _relative_path(value: Any, label: str) -> PurePosixPath:
    if not isinstance(value, str) or not value or "\\" in value:
        raise ConfigurationError(f"{label} must be a non-empty POSIX relative path")
    posix = PurePosixPath(value)
    windows = PureWindowsPath(value)
    if value == ".":
        return posix
    if posix.is_absolute() or windows.is_absolute() or windows.drive or any(part in ("", ".", "..") for part in value.split("/")):
        raise ConfigurationError(f"{label} must not be absolute or contain traversal")
    return posix


def confined_path(root: Path, value: Any, label: str, *, must_exist: bool = True) -> tuple[Path, str]:
    relative = _relative_path(value, label)
    root_real = root.resolve(strict=True)
    candidate = root.joinpath(*relative.parts)
    try:
        resolved = candidate.resolve(strict=must_exist)
        resolved.relative_to(root_real)
    except (OSError, RuntimeError, ValueError) as exc:
        raise ConfigurationError(f"{label} escapes its allowed directory or is unavailable") from exc
    return resolved, relative.as_posix()


def _integer(value: Any, label: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool):
        raise ConfigurationError(f"{label} must be an integer")
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise ConfigurationError(f"{label} must be an integer") from exc
    if str(number) != str(value).strip() or not minimum <= number <= maximum:
        raise ConfigurationError(f"{label} must be between {minimum} and {maximum}")
    return number


def load_assessment(workspace: Path, template_dir: Path, expected_slug: str, env_kernel: str,
                    env_cell_timeout: int, env_execution_timeout: int) -> AssessmentConfig:
    if not SLUG_RE.fullmatch(expected_slug) or ".." in expected_slug:
        raise ConfigurationError("ASSESSMENT_SLUG must be a simple slug")
    config_path = template_dir / "notebook-assessment.json"
    if not template_dir.is_dir() or template_dir.is_symlink():
        raise ConfigurationError("assessment template is missing")
    if config_path.is_symlink():
        raise ConfigurationError("notebook-assessment.json must not be a symlink")
    try:
        raw = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigurationError("notebook-assessment.json is missing or invalid JSON") from exc
    if (not isinstance(raw, dict) or isinstance(raw.get("schemaVersion"), bool)
            or raw.get("schemaVersion") != 1):
        raise ConfigurationError("notebook-assessment.json must use schemaVersion 1")
    required = {"schemaVersion", "slug", "notebookPath", "kernelName", "workingDirectory",
                "cellTimeoutSeconds", "executionTimeoutSeconds", "testCommand", "maxScore"}
    if set(raw) != required:
        raise ConfigurationError("notebook-assessment.json fields do not match schemaVersion 1")
    slug = raw.get("slug")
    if not isinstance(slug, str) or slug != expected_slug or not SLUG_RE.fullmatch(slug) or ".." in slug:
        raise ConfigurationError("assessment slug does not match ASSESSMENT_SLUG")
    notebook, notebook_rel = confined_path(workspace, raw["notebookPath"], "notebookPath")
    if not notebook.is_file() or notebook.stat().st_size > MAX_NOTEBOOK_BYTES:
        raise ConfigurationError("configured notebook is missing or exceeds the size limit")
    working, working_rel = confined_path(workspace, raw["workingDirectory"], "workingDirectory")
    if not working.is_dir():
        raise ConfigurationError("workingDirectory must name a directory")
    kernel = raw.get("kernelName")
    if not isinstance(kernel, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", kernel) or kernel != env_kernel:
        raise ConfigurationError("kernelName must match KERNEL_NAME")
    raw_cell = _integer(raw["cellTimeoutSeconds"], "cellTimeoutSeconds", 1, 3600)
    raw_total = _integer(raw["executionTimeoutSeconds"], "executionTimeoutSeconds", 1, 3600)
    test_command = raw.get("testCommand")
    if test_command != "python -m pytest tests -q":
        raise ConfigurationError("testCommand must be 'python -m pytest tests -q'")
    max_score = _integer(raw["maxScore"], "maxScore", 1, 10000)
    tests_path, _tests_relative = confined_path(template_dir, "tests", "tests")
    if not tests_path.is_dir():
        raise ConfigurationError("assessment tests directory is missing")
    data_path, _data_relative = confined_path(template_dir, "data", "data")
    if not data_path.is_dir():
        raise ConfigurationError("assessment data directory is missing")
    # Environment settings are the operator's bounded runtime overrides.
    cell_timeout = min(env_cell_timeout, raw_cell)
    total_timeout = min(env_execution_timeout, raw_total)
    return AssessmentConfig(slug, notebook, notebook_rel, kernel, working, working_rel,
                            cell_timeout, total_timeout, test_command, max_score, tests_path)


def load_config() -> RuntimeConfig:
    slug = os.environ.get("ASSESSMENT_SLUG", "sales-analysis")
    if not SLUG_RE.fullmatch(slug) or ".." in slug:
        raise ConfigurationError("ASSESSMENT_SLUG must be a simple slug")
    workspace = Path(os.environ.get("WORKSPACE_DIR", "/home/coder/project"))
    results = Path(os.environ.get("RESULTS_DIR", "/home/coder/results"))
    if not workspace.is_absolute() or not results.is_absolute():
        raise ConfigurationError("WORKSPACE_DIR and RESULTS_DIR must be absolute paths")
    kernel = os.environ.get("KERNEL_NAME", "drip-python")
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", kernel):
        raise ConfigurationError("KERNEL_NAME is invalid")
    cell = _integer(os.environ.get("CELL_TIMEOUT_SECONDS", "30"), "CELL_TIMEOUT_SECONDS", 1, 3600)
    total = _integer(os.environ.get("EXECUTION_TIMEOUT_SECONDS", "300"), "EXECUTION_TIMEOUT_SECONDS", 1, 3600)
    if not workspace.is_dir():
        raise ConfigurationError("workspace is missing")
    template_root = Path(os.environ.get("TEMPLATE_ROOT", "/opt/templates"))
    if not template_root.is_absolute():
        raise ConfigurationError("TEMPLATE_ROOT must be an absolute path")
    template_dir = template_root / slug
    assessment = load_assessment(workspace, template_dir, slug, kernel, cell, total)
    return RuntimeConfig(slug, workspace.resolve(), results.resolve(strict=False), template_dir.resolve(strict=True), kernel,
                         assessment.cell_timeout_seconds, assessment.execution_timeout_seconds,
                         assessment)


def check_tree_size(root: Path, *, max_bytes: int = MAX_WORKSPACE_BYTES) -> int:
    total = 0
    root_real = root.resolve(strict=True)
    for path in root.rglob("*"):
        if path.is_symlink():
            raise ConfigurationError(f"workspace contains a symlink: {path.relative_to(root)}")
        if path.is_file():
            total += path.stat().st_size
            if total > max_bytes:
                raise ConfigurationError("workspace exceeds the snapshot size limit")
    return total
