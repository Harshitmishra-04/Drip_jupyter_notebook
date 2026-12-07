#!/bin/bash
set -euo pipefail

assessment_slug="${ASSESSMENT_SLUG:-sales-analysis}"
workspace_dir="${WORKSPACE_DIR:-/home/coder/project}"
results_dir="${RESULTS_DIR:-/home/coder/results}"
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

mkdir -p "$workspace_dir" "$results_dir"
# Seed only a fresh workspace so saved candidate files are never overwritten.
if [ -z "$(find "$workspace_dir" -mindepth 1 -maxdepth 1 -print -quit)" ]; then
  cp -R "$template_dir"/. "$workspace_dir"/
fi

cd "$workspace_dir"
setsid code-server \
  --bind-addr 0.0.0.0:8080 \
  --auth none \
  --disable-telemetry \
  "$workspace_dir" &
code_server_pid=$!

setsid /opt/venv/bin/python -m runtime.api &
api_pid=$!

stop_services() {
  local pid
  for pid in "$code_server_pid" "$api_pid"; do
    kill -TERM -- "-$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null || true
  done
  for _ in $(seq 1 50); do
    local running=0
    for pid in "$code_server_pid" "$api_pid"; do
      kill -0 "$pid" 2>/dev/null && running=1 || true
    done
    [ "$running" -eq 0 ] && break
    sleep 0.1
  done
  for pid in "$code_server_pid" "$api_pid"; do
    kill -KILL -- "-$pid" 2>/dev/null || true
    kill -KILL "$pid" 2>/dev/null || true
    wait "$pid" 2>/dev/null || true
  done
}

on_signal() {
  local signal_name="$1"
  trap - TERM INT
  echo "Received $signal_name; stopping code-server and grading API" >&2
  stop_services
  exit 143
}
trap 'on_signal TERM' TERM
trap 'on_signal INT' INT

set +e
wait -n "$code_server_pid" "$api_pid"
status=$?
set -e
echo "Required service exited (status=$status); stopping the remaining service" >&2
stop_services
exit 1
