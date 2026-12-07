# Sales analysis assessment

Open `assessment.ipynb` and complete `clean_data(df)` and `summarize_sales(df)`. The input contract is `transaction_id`, `date`, `category`, and `amount`. Return those columns in that order; use string IDs/categories, `datetime64[ns]` dates, and `float64` amounts. Sort cleaned rows by date then transaction ID, both ascending. The summary columns are `category` and `total_sales`, sorted by category, with totals rounded to two decimal places.

The committed CSV deliberately includes these anomalies and required policies:

- The repeated `tx-2` transaction must be counted once (keep the first row for each transaction ID).
- A row with a missing amount must be removed because it cannot contribute to a total.
- A row with a missing category must be labeled `Uncategorized` so its amount is retained.
- Category labels with leading/trailing spaces or inconsistent casing must be trimmed and normalized to title case.
- The remaining categories are summed independently; the chart must be written to `results/sales-by-category.png`.

The public checks evaluate fresh-kernel outputs using a fixed fixture: Books 100 + 50, with the second `tx-2` duplicated, Software 200, and one missing amount removed. Expected totals are Books 150, Software 200, grand total 350. Counting the duplicate makes Books 250 and fails.

Grading runs the **saved notebook on disk** in a new kernel. Unsaved browser edits and old interactive variables or outputs do not affect the result. The runtime executes a trusted check cell after candidate cells and writes bounded JSON; a separate pytest process reads that file through `CHECK_ARTIFACTS_PATH` because it cannot access variables in the notebook kernel.

This is a public candidate-side assessment. A notebook running inside the candidate container is not a tamper-proof private grader. Production private checks must run in a separate trusted grading service.
