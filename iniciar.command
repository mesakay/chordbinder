#!/bin/bash
# ChordBinder: doble clic en macOS (o `./iniciar.command` en Linux).
cd "$(dirname "$0")" || exit 1
MARK=".venv/installed-2.0.0"
if [ ! -f "$MARK" ]; then
  echo "Preparando ChordBinder por primera vez (tarda un par de minutos)..."
  PY=$(command -v python3 || command -v python)
  if [ -z "$PY" ]; then echo "No encontré Python 3: instalalo desde https://www.python.org/downloads/"; read -r; exit 1; fi
  "$PY" -m venv .venv && .venv/bin/python -m pip install --quiet --upgrade pip \
    && .venv/bin/python -m pip install --quiet -e . && touch "$MARK" || { echo "Falló la instalación."; read -r; exit 1; }
fi
echo "Abriendo ChordBinder en el navegador. Para cerrarlo, cerrá esta ventana o Ctrl+C."
exec .venv/bin/python -m chordbinder web
