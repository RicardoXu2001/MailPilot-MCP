#!/bin/bash
set -euo pipefail
[[ "$GITHUB_ACTIONS" == true && "$RUNNER_ENVIRONMENT" == github-hosted ]] || exit 1
arch=universal2
test "$(uname -m)" = x86_64
export MAILPILOT_HOME="$RUNNER_TEMP/MailPilot Test"
kc="$RUNNER_TEMP/mailpilot-test.keychain-db"
pass="$(openssl rand -hex 24)"
security create-keychain -p "$pass" "$kc"
security unlock-keychain -p "$pass" "$kc"
security list-keychains -d user -s "$kc"
security default-keychain -d user -s "$kc"
pkg="$RUNNER_TEMP/python.pkg"
curl --fail --silent --show-error --location --retry 3 https://www.python.org/ftp/python/3.14.11/python-3.14.11-macos11.pkg -o "$pkg"
echo "ce89b7aaf6567e80fb08ff2e99626c5779ebf40cba81bcae477060a4b7eefbf9  $pkg" | shasum -a 256 --check
sudo installer -pkg "$pkg" -target /
/Library/Frameworks/Python.framework/Versions/3.14/bin/python3.14 -m venv "$RUNNER_TEMP/mp-env"
source "$RUNNER_TEMP/mp-env/bin/activate"
python -m pip install --disable-pip-version-check -q -r requirements.txt pyinstaller==6.22.3 pyinstaller-hooks-contrib==2026.11 pillow==13.0.0
python packaging_macos/universal.py
python packaging_macos/icon.py
python packaging_macos/notices.py
python -m PyInstaller --clean --noconfirm --windowed --onedir --name MailPilot \
    --target-arch universal2 --icon MailPilot.icns --osx-bundle-identifier com.ricardoxu.mailpilot \
    --copy-metadata mcp --copy-metadata keyring --collect-submodules uvicorn \
    --hidden-import keyring.backends.macOS --hidden-import google.auth.transport.requests \
    --collect-data certifi --add-data 'automation.example.toml:.' --add-data 'ThirdPartyNotices.txt:.' \
    --exclude-module pytest --exclude-module PIL --log-level WARN mac_app.py
app="dist/MailPilot.app"
python packaging_macos/universal.py "$app"
codesign --force --deep --sign - --timestamp=none "$app"
codesign --verify --deep --strict "$app"
mkdir -p "disk/Apps"
ditto "$app" "disk/Apps/MailPilot.app"
ln -s /Applications disk/Apps/Applications
out="MailPilot-macOS-$arch.dmg"
hdiutil create -quiet -fs HFS+ -format UDZO -volname MailPilot -srcfolder disk/Apps "$out"
hdiutil verify "$out"
mount="$RUNNER_TEMP/MailPilot Disk"
hdiutil attach -nobrowse -readonly -mountpoint "$mount" "$out"
trap 'hdiutil detach "$mount" || true' EXIT
installed="$RUNNER_TEMP/Test Applications/MailPilot.app"
ditto "$mount/MailPilot.app" "$installed"
codesign --verify --deep --strict "$installed"
python packaging_macos/check.py "$installed/Contents/MacOS/MailPilot"
shasum -a 256 "$out" > "$out.sha256"
