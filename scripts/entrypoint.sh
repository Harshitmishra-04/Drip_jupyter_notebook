#!/bin/sh
set -eu

assessment_slug="${ASSESSMENT_SLUG:-sales-analysis}"
workspace_dir="${WORKSPACE_DIR:-/home/coder/project}"
template_root="/opt/templates"
template_dir="$template_root/$assessment_slug"

case "$assessment_slug" in
  ''|*[!a-zA-Z0-9._-]*|.*|*..*)
    echo "ASSESSMENT_SLUG must be a simple folder name" >&2
    exit 2
    ;;
esac

if [ ! -d "$template_dir" ] || [ -L "$template_dir" ]; then
  echo "Assessment template not found or is a symlink: $template_dir" >&2
  exit 2
fi

mkdir -p "$workspace_dir"
# Seed only a fresh workspace so saved candidate files are never overwritten.
if [ -z "$(find "$workspace_dir" -mindepth 1 -maxdepth 1 -print -quit)" ]; then
  cp -R "$template_dir"/. "$workspace_dir"/
fi

cd "$workspace_dir"
exec code-server \
  --bind-addr 0.0.0.0:8080 \
  --auth none \
  --disable-telemetry \
  "$workspace_dir"
