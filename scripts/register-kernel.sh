#!/bin/sh
set -eu

kernel_name="${KERNEL_NAME:-drip-python}"
case "$kernel_name" in
  ''|*[!a-zA-Z0-9._-]*)
    echo "KERNEL_NAME must contain only letters, numbers, dots, underscores, and hyphens" >&2
    exit 2
    ;;
esac

/opt/venv/bin/python -m ipykernel install \
  --prefix=/opt/venv \
  --name="$kernel_name" \
  --display-name="Python (DRIP)"
