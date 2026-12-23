#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

UV_BIN="${UV:-}"
if [[ -z "$UV_BIN" ]] && command -v uv >/dev/null 2>&1; then
  UV_BIN="$(command -v uv)"
fi
if [[ -z "$UV_BIN" && -x "$HOME/.local/bin/uv" ]]; then
  UV_BIN="$HOME/.local/bin/uv"
fi

if [[ -z "$UV_BIN" ]]; then
  echo "[1/4] uv not found. Installing uv for the current user..."
  curl -LsSf https://astral.sh/uv/install.sh | sh
  UV_BIN="$HOME/.local/bin/uv"
fi

if [[ ! -x "$UV_BIN" ]]; then
  echo "uv installation failed. Please install uv manually: https://docs.astral.sh/uv/" >&2
  exit 1
fi

echo "[2/4] Installing project-local Python 3.12..."
export UV_PYTHON_INSTALL_DIR="$ROOT/.python"
"$UV_BIN" python install 3.12 --install-dir "$ROOT/.python"

echo "[3/4] Creating .venv and installing dependencies..."
"$UV_BIN" venv --python 3.12 "$ROOT/.venv" --clear
"$UV_BIN" pip install --python "$ROOT/.venv/bin/python" -e "$ROOT"

echo "[4/4] Verifying installation..."
"$ROOT/.venv/bin/python" -c "import PySide6, mijia_assistant"

echo "Setup completed: $ROOT/.venv"
