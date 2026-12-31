import sys
from unittest.mock import Mock
from pathlib import Path

import pytest
from cryptography.fernet import InvalidToken

import gmail
import local_storage as storage
import outbox


def test_platform_directories(tmp_path):
    marker = tmp_path/"data-dir.txt"
    assert storage.data_home("darwin", tmp_path, {}, marker) == (
        tmp_path/"Library"/"Application Support"/"MailPilot")
    assert storage.data_home("win32", tmp_path, {}, marker) == tmp_path/"AppData"/"Local"/"MailPilot"
    marker.write_text(str(tmp_path/"shared"), encoding="utf-8-sig")
    assert storage.data_home("darwin", tmp_path, {}, marker) == tmp_path/"shared"
    assert storage.data_home("darwin", tmp_path, {"MAILPILOT_HOME":str(tmp_path)}, marker) == tmp_path


def test_keychain_roundtrip_and_tampering(tmp_path):
    backend = Mock()
    keys = {}
    backend.get_password.side_effect = lambda service, account: keys.get((service, account))
    backend.set_password.side_effect = lambda service, account, key: keys.update({(service, account):key})
    account = storage.key_id(tmp_path)
    cipher = storage.keychain_cipher(backend, account, True)
    token = cipher.encrypt("中文试稿".encode())
    reopened = storage.keychain_cipher(backend, account, False)
    assert reopened.decrypt(token).decode() == "中文试稿"
    backend.set_password.assert_called_once()
    with pytest.raises(InvalidToken):
        reopened.decrypt(token[:-6] + b"broken")
    with pytest.raises(storage.Problem, match="KEYCHAIN_KEY_MISSING"):
        storage.keychain_cipher(backend, "other", False)


def test_mac_browser_uses_system_open(monkeypatch):
    run = Mock(return_value=Mock(returncode=0))
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(gmail.subprocess, "run", run)
    url = "https://accounts.google.com/test?a=one&b=two"
    assert gmail.LoginBrowser().open(url)
    assert run.call_args.args[0] == ["/usr/bin/open", url]


def test_posix_dialog_has_no_windows_flags(monkeypatch):
    monkeypatch.delattr(outbox.subprocess, "CREATE_NO_WINDOW", raising=False)
    run = Mock(return_value=Mock(returncode=2))
    monkeypatch.setattr(outbox.subprocess, "run", run)
    assert outbox.confirm("test") is False
    assert run.call_args.kwargs["creationflags"] == 0
    assert run.call_args.kwargs["input"] == b"test"


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS Keychain integration")
def test_mac_real_keychain(tmp_path, monkeypatch):
    from keyring.backends.macOS import Keyring
    monkeypatch.setattr(storage, "HOME", tmp_path)
    key = storage.key_id(tmp_path)
    try:
        raw = storage.seal(b"test")
        storage.mac_cipher.cache_clear()
        assert storage.unseal(raw) == b"test"
        assert raw != b"test"
    finally:
        storage.mac_cipher.cache_clear()
        if Keyring().get_password(storage.SERVICE, key):
            Keyring().delete_password(storage.SERVICE, key)


def test_generated_host_configuration(tmp_path):
    import asyncio
    import json
    import shutil
    import subprocess
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    project = tmp_path / "MailPilot MCP"
    project.mkdir()
    for source in Path(__file__).resolve().parent.glob("*.py"):
        shutil.copy2(source, project)
    subprocess.run([sys.executable, "mailpilot.py", "config"], cwd=project, check=True)
    spec = json.loads((project / "configs/mcp.json").read_text(encoding="utf8"))["mcpServers"]["mailpilot"]
    assert spec["command"] == sys.executable
    assert spec["args"] == [str((project / "mailpilot.py").resolve())]
    async def check():
        params = StdioServerParameters(**spec, cwd=str(tmp_path),
                                       env={"MAILPILOT_HOME": str(tmp_path / "Application Support")})
        async with stdio_client(params) as pipes:
            async with ClientSession(*pipes) as client:
                await client.initialize()
                assert len((await client.list_tools()).tools) == 10
                result = await client.call_tool("mail_health", {})
                assert json.loads(result.content[0].text)["reason"] == "LOGIN_REQUIRED"
    asyncio.run(check())


@pytest.mark.skipif(sys.platform != "linux", reason="Linux permissions")
def test_cloud_restart(tmp_path, monkeypatch):
    import subprocess
    import json
    monkeypatch.delenv("MAILPILOT_KEY_FILE")
    monkeypatch.delenv("MAILPILOT_HOME", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    cmd = [sys.executable, "dhwork_cloud.py"]
    first = json.loads(subprocess.check_output(cmd + ["init"]))
    assert first == json.loads(subprocess.check_output(cmd + ["check"]))
    assert subprocess.run(cmd + ["check", "--execute"]).returncode != 0
    run = subprocess.run(cmd + ["run", "--job", "demo", "--tz", "Asia/Shanghai"],
                         capture_output=True)
    assert run.returncode == 1 and b"LOGIN_REQUIRED" in run.stderr
    key = tmp_path / ".config/mailpilot/storage.key"
    key.chmod(0o644)
    assert subprocess.run(cmd + ["check"]).returncode == 1
    key.unlink()
    assert subprocess.run(cmd + ["init"]).returncode == 1
    assert not key.exists()
