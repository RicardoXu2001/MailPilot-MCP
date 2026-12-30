#!/bin/bash
# macOS tools only. No admin rights, shell profile edits or account data.
set -euo pipefail
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
umask 077
fail() { echo "$*" >&2; exit 1; }
[[ "$(uname -s)" == Darwin && "$EUID" != 0 ]] || fail "Run as the signed-in Mac user."
base='https://github.com/RicardoXu2001/MailPilot-MCP/releases/download/mac-v0.4.0-beta.3'
sha='ddfad75aaec27611dd4ecb4e2c35a595db781a110d2f52c67ed0d60ef0ee5a5a'
app="$HOME/Applications/MailPilot.app"
if [[ ! -e "$app" && -d /Applications/MailPilot.app ]]; then app=/Applications/MailPilot.app; fi
exe="$app/Contents/MacOS/MailPilot"
config="$HOME/Library/Application Support/MailPilot/configs/mcp.json"
tmp=$(mktemp -d)
mounted=no
stage=''
cleanup() {
    set +e
    if [[ "$mounted" == yes ]]; then hdiutil detach "$tmp/disk" >/dev/null || return; fi
    if [[ -n "$stage" ]]; then rm -f "$stage"; fi
    rm -f "$tmp/app.dmg" "$tmp/before"
    if [[ -d "$tmp/disk" ]]; then rmdir "$tmp/disk"; fi
    rmdir "$tmp"
    return 0
}
trap cleanup EXIT
case "${1:-install}" in
install)
    if [[ ! -e "$app" && ! -L "$app" ]]; then
        curl -fsSL --proto '=https' --proto-redir '=https' --retry 3 --max-time 300 \
            "$base/MailPilot-macOS-universal2.dmg" -o "$tmp/app.dmg"
        echo "$sha  $tmp/app.dmg" | shasum -a 256 -c -
        hdiutil attach -readonly -nobrowse -mountpoint "$tmp/disk" "$tmp/app.dmg" >/dev/null
        mounted=yes
        src="$tmp/disk/MailPilot.app"
        codesign --verify --deep --strict "$src"
        mkdir -p "$HOME/Applications"
        mkdir "$app"
        ditto "$src" "$app"
        codesign --verify --deep --strict "$app"
        hdiutil detach "$tmp/disk" >/dev/null
        mounted=no
    fi
    [[ -x "$exe" ]] || fail "Existing app incomplete. Inspect $app before retrying."
    echo "MCP command: $exe"
    echo "MCP args: [\"stdio\"]"
    echo "Import after first launch: $config"
    if ! open "$app"; then fail "Open MailPilot in Finder to complete first launch."; fi
    ;;
--merge)
    [[ $# == 2 && "$2" == /* && -f "$2" && ! -L "$2" ]] || fail "Specify an existing absolute host JSON path."
    host="$2"
    [[ -x "$exe" && -f "$config" && ! "$host" -ef "$config" ]] || fail "Launch MailPilot first and select a separate host file."
    cp "$host" "$tmp/before"
    stage=$(mktemp "$host.mailpilot.XXXXXX")
    osascript -l JavaScript - "$tmp/before" "$config" "$exe" "$stage" <<'JS'
ObjC.import('Foundation')
function read(path) {
    return JSON.parse(ObjC.unwrap($.NSString.stringWithContentsOfFileEncodingError(path, $.NSUTF8StringEncoding, null)))
}
function merge(doc, source, exe) {
    const servers = doc.mcpServers
    if (!servers || typeof servers !== 'object' || Array.isArray(servers))
        throw Error('Expected an existing mcpServers object')
    const entry = source.mcpServers.mailpilot
    if (entry.command !== exe || JSON.stringify(entry.args) !== '["stdio"]' || Object.keys(entry).length !== 2)
        throw Error('Unexpected MailPilot config. Reopen the installed app.')
    if ('mailpilot' in servers) {
        const old = servers.mailpilot
        if (!old || old.command !== exe || JSON.stringify(old.args) !== '["stdio"]')
            throw Error('Existing mailpilot differs. No change made.')
        return ''
    }
    servers.mailpilot = entry
    return JSON.stringify(doc, null, 2)
}
function run(args) {
    const text = merge(read(args[0]), read(args[1]), args[2])
    if (!text) return
    const output = $(text + "\n")
    if (!output.writeToFileAtomicallyEncodingError(args[3], false, $.NSUTF8StringEncoding, null))
        throw Error("Could not stage host configuration")
    if (JSON.stringify(read(args[3])) !== JSON.stringify(JSON.parse(text)))
        throw Error("Host configuration did not round-trip")
}
JS
    if ! grep -q '[^[:space:]]' "$stage"; then echo "Already registered."; exit 0; fi
    backup=$(mktemp "$host.backup.XXXXXX")
    cat "$tmp/before" > "$backup"
    cmp -s "$host" "$backup" || fail "Host configuration changed. Retry."
    mv "$stage" "$host"
    stage=''
    echo "Registered mailpilot. Backup: $backup"
    ;;
*) fail "Usage: bash install-mac.sh [--merge /absolute/path/to/host.json]" ;;
esac
