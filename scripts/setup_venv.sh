#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PYTHON_BIN="$(ls -d .python/cpython-*/bin/python3 2>/dev/null | head -n 1 || true)"
if [[ -z "$PYTHON_BIN" ]]; then
  echo "未找到项目内 Python，请先通过 uv 安装到 .python 目录。" >&2
  exit 1
fi

uv venv --python "$PYTHON_BIN" .venv
uv pip install --python .venv/bin/python -e .

echo "初始化完成：$ROOT/.venv"
