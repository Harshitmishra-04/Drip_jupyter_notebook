import json
import os
from pathlib import Path


def _stats():
    path = Path(os.environ["CHECK_ARTIFACTS_PATH"])
    return json.loads(path.read_text(encoding="utf-8"))["statistics"]


def test_count_and_mean():
    summary = _stats()
    assert summary["count"] == 4
    assert summary["mean"] == 2.5


def test_median():
    assert _stats()["median"] == 2.0


def test_minimum_maximum_and_sample_standard_deviation():
    summary = _stats()
    assert summary["minimum"] == 1.0
    assert summary["maximum"] == 5.0
    assert round(summary["sample_stddev"], 5) == 1.73205


def test_distribution_plot_is_a_nonempty_png():
    plot = json.loads(Path(os.environ["CHECK_ARTIFACTS_PATH"]).read_text(encoding="utf-8"))["plot"]
    assert plot["exists"] is True
    assert plot["validPng"] is True
    assert plot["bytes"] > 24
