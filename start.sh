#!/usr/bin/env bash
set -eu
cd -- "$(dirname -- "$0")"
export PYTHONUTF8=1 PYTHONNOUSERSITE=1
unset PYTHONPATH
for py in .venv/bin/python python3.12 python3.11 python3; do
    if command -v "$py" >/dev/null 2>&1 && "$py" -I -c 'import sys; sys.exit(not ((3,11) <= sys.version_info[:2] <= (3,12) and sys.maxsize > 2**32))'; then
        exec "$py" scripts/bootstrap.py "$@"
    fi
done
echo "Python 3.12 və ya 3.11 (64 bit) tələb olunur. docs/SETUP.md faylına baxın." >&2
exit 1
