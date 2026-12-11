#!/bin/bash
cd "$(dirname "$0")" || exit 1
set -e
dep="pypdf,reportlab,pypdfium2,PIL"
runtime="$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3"
for interpreter in ".venv/bin/python3" "$runtime" "$(command -v python3)"; do
  if [ -x "$interpreter" ] && "$interpreter" -c "import $dep" 2>/dev/null; then
    exec "$interpreter" server.py --open
  fi
done
python3 -m venv .venv
.venv/bin/python3 -m pip install -r requirements.txt
exec .venv/bin/python3 server.py --open
