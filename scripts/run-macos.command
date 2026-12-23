#!/usr/bin/env bash

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

./scripts/run.sh "$@"
STATUS=$?

if [[ $STATUS -ne 0 ]]; then
  echo
  read -r -p "启动失败（退出码 $STATUS），按回车键关闭窗口..." _
fi

exit $STATUS
