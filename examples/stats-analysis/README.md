# Basic statistics starter

Open `assessment.ipynb` and implement `describe_values(values)`. It must return a mapping with `count`, `mean`, `median`, `minimum`, `maximum`, and sample standard deviation (`sample_stddev`). Read the measurements from `data/measurements.csv` and save a non-empty PNG chart at `results/distribution.png`.

The notebook includes a small Markdown brief, a data preview, the summary table, and a distribution plot. The public checks use the fixed values `[1, 2, 2, 5]`; the expected count is 4, mean 2.5, median 2, minimum 1, maximum 5, and sample standard deviation approximately 1.73205. Complete the function and run every cell from a fresh kernel before submitting.

This template uses only packages already installed in the base runtime. A template that needs additional packages requires a derived image with a separate pinned runtime lock; do not install candidate-selected packages into the shared image.

Grading executes the saved notebook from disk in a new kernel. Unsaved browser edits and earlier interactive variables do not affect the result. Public checks execute in this candidate container and are not a tamper-proof private grader; private checks belong in a separate trusted grader.
