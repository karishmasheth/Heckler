#!/bin/bash
# Starts Brian. The first time, it also sets him up (about a minute).
cd "$(dirname "$0")" || exit 1

if [ "$(uname)" != "Darwin" ]; then
  echo "Brian only runs on a Mac for now. The README explains why."
  exit 1
fi

# Stops Anaconda settings leaking in.
unset PYTHONHOME PYTHONPATH

# Finds a Python he can use: 3.11 to 3.14, from python.org or Homebrew.
# To choose one yourself, run: HECKLER_PYTHON=/path/to/python3 bash start.sh
find_python() {
  if [ -n "$HECKLER_PYTHON" ]; then echo "$HECKLER_PYTHON"; return; fi
  for V in 3.12 3.13 3.14 3.11; do
    for P in "/Library/Frameworks/Python.framework/Versions/$V/bin/python$V" \
             "/opt/homebrew/bin/python$V" "/usr/local/bin/python$V"; do
      if [ -x "$P" ] && "$P" -c "import venv, ensurepip, ssl" >/dev/null 2>&1; then echo "$P"; return; fi
    done
  done
}

# requirements.done is a copy of the list that was last installed.
if ! cmp -s requirements.txt .venv/requirements.done || ! .venv/bin/python -c "" >/dev/null 2>&1; then
  PYTHON="$(find_python)"
  if [ -z "$PYTHON" ] || [ ! -x "$PYTHON" ]; then
    echo "Brian needs Python, which is free, and I can't find it on this Mac."
    echo "1. Open https://www.python.org/downloads/release/python-31210/"
    echo "2. Near the bottom, click 'macOS 64-bit universal2 installer', open it and click through to the end."
    echo "3. Run the same command again."
    exit 1
  fi
  echo "Setting Brian up. This needs the internet and takes about a minute..."
  "$PYTHON" -m venv --clear .venv \
    && .venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt \
    && cp requirements.txt .venv/requirements.done \
    || { echo "Setup did not finish. The lines above say why."; exit 1; }
  echo "Setup done."
fi

if [ "$1" = "--test-key" ]; then
  exec .venv/bin/python -m heckler.think
fi
exec .venv/bin/python -m heckler
