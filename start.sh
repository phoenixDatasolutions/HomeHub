#!/bin/sh
# Starts Home Hub on Mac and Linux. The first time it also gets what is needed, inside this folder only.
cd "$(dirname "$0")" || exit 1
PY=$(command -v python3 || command -v python) || { echo "Install Python 3.10 or newer first: https://www.python.org/downloads/"; exit 1; }
"$PY" -c 'import sys; sys.exit(sys.version_info < (3, 10))' || { echo "Home Hub needs Python 3.10 or newer: https://www.python.org/downloads/"; exit 1; }
if [ ! -x .venv/bin/python ]; then
  echo "Getting ready. This happens only once."
  "$PY" -m venv .venv || { echo "Could not prepare. On Debian and Ubuntu, run: sudo apt install python3-venv"; rm -rf .venv; exit 1; }
fi
.venv/bin/python -c 'import PIL' 2>/dev/null || .venv/bin/python -m pip install --quiet "Pillow>=10" || exit 1
exec .venv/bin/python -m homehub --open "$@"
