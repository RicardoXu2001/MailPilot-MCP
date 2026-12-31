#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
python="${PYTHON:-python3}"
"$python" -c 'import sys; assert sys.platform=="linux" and sys.version_info >= (3,11), "Linux Python 3.11+ required"'
"$python" dhwork_cloud.py probe
if [[ ! -x .cloud/bin/python ]]; then "$python" -m venv .cloud; fi
.cloud/bin/python -m pip install --disable-pip-version-check -q -r requirements.txt
.cloud/bin/python dhwork_cloud.py init
.cloud/bin/python mailpilot.py config
