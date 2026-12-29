#!/bin/bash
# Starts Brian. The first time, it also sets him up (about a minute).
cd "$(dirname "$0")" || exit 1

# Stops Anaconda settings leaking in.
unset PYTHONHOME PYTHONPATH

# To use a different Python, run: HECKLER_PYTHON=/path/to/python3 bash start.sh
PYTHON="${HECKLER_PYTHON:-/Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12}"

if [ ! -x "$PYTHON" ]; then
  echo "I can't find Python 3.12 from python.org on this Mac."
  echo "Download the macOS installer from https://www.python.org/downloads/release/python-31210/"
  echo "Open it, click through to the end, then run this again."
  exit 1
fi

# requirements.done is a copy of the list that was last installed.
if ! cmp -s requirements.txt .venv/requirements.done; then
  echo "Setting Brian up. This needs the internet and takes about a minute..."
  "$PYTHON" -m venv .venv \
    && .venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt \
    && cp requirements.txt .venv/requirements.done \
    || { echo "Setup did not finish. The lines above say why."; exit 1; }
  echo "Setup done."
fi

if [ "$1" = "--test-key" ]; then
  exec .venv/bin/python -m heckler.think
fi
exec .venv/bin/python -m heckler
