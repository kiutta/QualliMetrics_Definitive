#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
if [[ -x "venv/bin/python" ]]; then
  exec "venv/bin/python" Launch.py
fi
printf '%s\n' "Ambiente Python não encontrado. Crie venv e instale requirements.txt antes de abrir."
exit 1
