import json
import sys
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest

import gmail
import mailpilot
import mac_app
import outbox


def test_packaged_paths(monkeypatch, tmp_path):
    binary = tmp_path / "Test Applications/MailPilot.app/Contents/MacOS/MailPilot"
    home = tmp_path / "Application Support/MailPilot"
    monkeypatch.setattr(sys, "executable", str(binary))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(gmail, "HOME", home)
    path = mailpilot.config()
    assert path == home / "configs/mcp.json"
    assert json.loads(path.read_text()) == {
        "mcpServers": {"mailpilot": {"command": str(binary), "args": ["stdio"]}}}
    run = Mock(return_value=Mock(returncode=2))
    monkeypatch.setattr(subprocess, "run", run)
    assert not outbox.confirm("private preview")
    assert run.call_args.args[0] == [str(binary), "--confirm"]
    assert run.call_args.kwargs["input"] == b"private preview"


def test_validate_desktop_client(tmp_path):
    p = tmp_path / "Desktop.json"
    info = dict(client_id="test", client_secret="local", token_uri=gmail.TOKEN_URL,
                auth_uri="https://accounts.google.com/o/oauth2/auth")
    p.write_text(json.dumps(dict(installed=info)))
    mac_app.validate_client(p)
    for invalid in [{"web": info}, {}, {"installed": dict(info, token_uri="https://example.org")}]:
        p.write_text(json.dumps(invalid))
        with pytest.raises(gmail.Problem, match="INVALID_CLIENT"):
            mac_app.validate_client(p)


def test_logout_keeps_policy_and_history(tmp_path, monkeypatch):
    monkeypatch.setattr(gmail, "AUTH", tmp_path / "gmail.enc")
    monkeypatch.setattr(gmail, "PENDING", tmp_path / "gmail-pending.enc")
    for name in ("gmail.enc", "gmail-pending.enc", "access.enc", "automation.toml", "outbox.sqlite3"):
        (tmp_path / name).touch()
    mailpilot.logout()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["automation.toml", "outbox.sqlite3"]
