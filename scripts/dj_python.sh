#!/bin/bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
python_bin="${TRAKTOR_PYTHON:-$(python3 "$root/scripts/install_dj_workbench.py" --python-path)}"
if [ ! -x "$python_bin" ] && [ -z "${TRAKTOR_PYTHON:-}" ]; then
  python_bin="$root/.venv-traktor/bin/python"
fi
if [ ! -x "$python_bin" ]; then
  echo 'DJ Python runtime missing. Run python3 scripts/install_dj_workbench.py from the project root.' >&2
  exit 2
fi
export PYTHONDONTWRITEBYTECODE=1
export DJ_ARRIE_PROJECT_ROOT="$root"
exec "$python_bin" "$@"
