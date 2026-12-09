#!/bin/bash
set -euo pipefail
project_dir="$(cd "$(dirname "$0")" && pwd)"
cd "$project_dir"
if [ "$#" -gt 0 ]; then
  exec "$project_dir/scripts/dj_python.sh" "$project_dir/scripts/dj_playlist_starter.py" "$@"
fi
"$project_dir/scripts/dj_python.sh" "$project_dir/scripts/dj_playlist_starter.py" || status=$?
if [ -t 0 ]; then
  read -r -p "Press Return to close." || true
fi
exit "${status:-0}"
