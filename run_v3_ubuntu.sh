#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"

if [[ $# -lt 1 ]]; then
  echo "Usage: $0 preflight|extract|train|validate|predict|demo"
  exit 2
fi

CMD="$1"
shift

PY=""

if [[ -n "${VSIGN_PYTHON:-}" ]]; then
  PY="$VSIGN_PYTHON"
else
  CANDIDATES=(
    "../.venv-vsign-v2/bin/python"
    ".venv/bin/python"
  )

  if [[ -n "${VIRTUAL_ENV:-}" ]]; then
    CANDIDATES+=("$VIRTUAL_ENV/bin/python")
  fi

  CANDIDATES+=("python3" "python")

  for candidate in "${CANDIDATES[@]}"; do
    if command -v "$candidate" >/dev/null 2>&1; then
      if "$candidate" -c \
        'import torch, mediapipe, numpy, sklearn' \
        >/dev/null 2>&1; then
        PY="$candidate"
        break
      fi
    fi
  done
fi

if [[ -z "$PY" || ! -x "$(command -v "$PY" 2>/dev/null || echo /nonexistent)" ]]; then
  echo "ERROR: No suitable Python environment found."
  echo "Set VSIGN_PYTHON to your configured Python executable."
  exit 2
fi

if [[ "$CMD" == "demo" ]]; then
  exec "$PY" -m vsign_v3.demo "$@"
else
  exec "$PY" -m vsign_v3.cli "$CMD" "$@"
fi
