"""Candidate-visible checks for the public sales-analysis assessment."""

import json
import os
from pathlib import Path


def _artifacts():
    path = Path(os.environ["CHECK_ARTIFACTS_PATH"])
    return json.loads(path.read_text(encoding="utf-8"))


def test_clean_data_removes_missing_amounts_and_duplicates():
    result = _artifacts()["clean_data"]
    assert result["columns"] == ["transaction_id", "date", "category", "amount"]
    assert result["dtypes"] == {
        "transaction_id": "string",
        "date": "datetime64[ns]",
        "category": "string",
        "amount": "float64",
    }
    rows = result["rows"]
    assert [row["transaction_id"] for row in rows] == ["tx-1", "tx-2", "tx-3"]
    assert [row["amount"] for row in rows] == [100.0, 50.0, 200.0]


def test_clean_data_normalizes_category_whitespace_case_and_missing():
    rows = _artifacts()["normalization"]
    assert [row["category"] for row in rows] == ["Software", "Uncategorized"]


def test_summarize_sales_totals_rounds_and_orders_fixture():
    rows = _artifacts()["summarize_sales"]
    assert rows == [
        {"category": "Books", "total_sales": 150.0},
        {"category": "Software", "total_sales": 200.0},
    ]
    assert round(sum(row["total_sales"] for row in rows), 2) == 350.0


def test_plot_artifact_exists_and_is_a_nonempty_png():
    plot = _artifacts()["plot"]
    assert plot["exists"] is True
    assert plot["validPng"] is True
    assert plot["bytes"] > 24
