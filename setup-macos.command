#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
if [[ "$(uname -s)" != Darwin ]]; then
  echo "此脚本仅供 macOS 使用。" >&2
  exit 1
fi
export PATH="/Library/Frameworks/Python.framework/Versions/3.14/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
if ! python3.14 -c 'import tkinter, ssl' 2>/dev/null; then
  echo "请先从 https://www.python.org/downloads/macos/ 安装带 Tk 的 Python 3.14 universal2，然后重新运行。" >&2
  exit 1
fi
python3.14 -m venv .venv
py="$PWD/.venv/bin/python"
"$py" -m pip install -r requirements.txt
"$py" mailpilot.py config
"$py" -c 'import gmail; gmail.check_storage(); print("加密存储检查通过。")'
echo "DHwork 配置文件：$PWD/configs/mcp.json"
echo "接下来运行 bash login-macos.command 完成 Gmail 授权。"
