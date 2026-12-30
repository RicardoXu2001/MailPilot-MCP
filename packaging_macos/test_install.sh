#!/bin/bash
set -euo pipefail
[[ "$RUNNER_ENVIRONMENT" == github-hosted && "$(uname)" == Darwin ]]
export MAILPILOT_HOME="$HOME/Library/Application Support/MailPilot"
bash -x install-mac.sh
exe="$HOME/Applications/MailPilot.app/Contents/MacOS/MailPilot"
"$exe" config
file="$RUNNER_TEMP/host config.json"
echo '{"other":true,"mcpServers":{"existing":{"command":"keep"}}}' > "$file.original"
cp "$file.original" "$file"
bash -x install-mac.sh --merge "$file"
cmp "$file.original" "$file".backup.*
cp "$file" "$file.once"
bash -x install-mac.sh --merge "$file"
cmp "$file.once" "$file"
test "$(plutil -extract mcpServers.mailpilot.command raw "$file")" = "$exe"
test "$(plutil -extract mcpServers.existing.command raw "$file")" = keep
echo '{"mcpServers":{"mailpilot":{"command":"different"}}}' > "$file.conflict"
cp "$file.conflict" "$file"
if bash -x install-mac.sh --merge "$file"; then exit 1; fi
cmp "$file" "$file.conflict"
"$exe" health | grep LOGIN_REQUIRED
