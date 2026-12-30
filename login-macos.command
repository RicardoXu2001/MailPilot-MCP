#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
py="$PWD/.venv/bin/python"
if [[ "$(uname -s)" != Darwin || ! -x "$py" ]]; then
  echo "请先在 Mac 上运行 bash setup-macos.command。" >&2
  exit 1
fi
if [[ $# -gt 0 ]]; then
  "$py" mailpilot.py login --client "$1" --access headers
elif "$py" -c 'import gmail, sys; sys.exit(0 if gmail.PENDING.exists() or gmail.AUTH.exists() else 1)'; then
  "$py" mailpilot.py login --resume
else
  client="$(/usr/bin/osascript -e 'POSIX path of (choose file with prompt "请选择你自己的 Google Desktop OAuth 客户端 JSON 文件")')"
  "$py" mailpilot.py login --client "$client" --access headers
fi
"$py" mailpilot.py health
