import asyncio
import base64
import json
import os
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client
import gmail
import mailpilot
import outbox

SCRIPT = str(Path(mailpilot.__file__).resolve())
FIELDS = dict(request_id="example", to=["bob@example.org"], cc=[], bcc=[],
              subject="测试", body="你好", reply_to_id="")


class Fake:
    account = "alice@example.com"
    count = 0
    lost = False

    def send(self, data, thread):
        self.count += 1
        if self.lost:
            raise TimeoutError
        return "abc"

    def verify(self, mid, rfc):
        return None if self.lost else "abc"


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.setattr(outbox, "confirm", lambda text: True)
    return outbox.Outbox(Fake(), tmp_path)


def test_immutable(box):
    draft = box.prepare(**FIELDS)
    assert "你好" in draft["preview"]
    assert box.prepare(**FIELDS) == draft
    assert "你好".encode() not in box.path.read_bytes()
    with pytest.raises(gmail.Problem, match="REQUEST_CONFLICT"):
        box.prepare(**dict(FIELDS, subject="changed"))
    with pytest.raises(gmail.Problem):
        box.prepare(**dict(FIELDS, subject="x\nBcc: a@example.org"))


def test_concurrent(box):
    ident = box.prepare(**FIELDS)["draft_id"]
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(box.request, [ident]*8))
    for _ in range(100):
        if box.status(ident)["state"] == "SENT_VERIFIED":
            break
        time.sleep(.02)
    assert box.status(ident)["state"] == "SENT_VERIFIED"
    assert box.api.count == 1
    assert box.row(ident)["payload"] is None


@pytest.mark.parametrize("case", ["cancel", "timeout", "expire", "crash", "ui_error"])
def test_failures(box, monkeypatch, case):
    ident = box.prepare(**FIELDS)["draft_id"]
    box.transition(ident, "READY", "WAITING")
    if case == "cancel":
        monkeypatch.setattr(outbox, "confirm", lambda text: False)
    if case == "ui_error":
        monkeypatch.setattr(outbox, "confirm", lambda text: 1/0)
    if case in ("expire", "crash"):
        if case == "crash":
            box.transition(ident, "WAITING", "SUBMITTING")
            box.api.lost = True
        with box.db() as db:
            db.execute("UPDATE drafts SET changed=changed-360")
        box = outbox.Outbox(box.api, box.path.parent)
    if case == "timeout":
        box.api.lost = True
    box.worker(ident)
    result = box.request(ident)
    assert result["state"] == dict(cancel="CANCELLED", timeout="UNKNOWN",
                                   expire="EXPIRED", crash="UNKNOWN", ui_error="CANCELLED")[case]
    assert box.api.count == int(case == "timeout")
    if case == "timeout":
        box.api.lost = False
        assert box.status(ident)["state"] == "SENT_VERIFIED"
        assert box.api.count == 1


def test_reply(monkeypatch):
    api = gmail.Gmail(None, Fake.account, "full")
    monkeypatch.setattr(api, "read", lambda item: {"messages": [dict(thread_id="t", headers={
        "from":"sender@example.com","reply-to":"reply@example.org",
        "message-id":"<a@example.com>", "subject":"原主题"})]})
    raw, thread, note = outbox.compose(api, [], "", "回复", [], [], "123")
    assert b"In-Reply-To: <a@example.com>" in raw and thread == "t"
    assert "reply@example.org" in outbox.preview(raw, note)


def test_provider(monkeypatch):
    api = gmail.Gmail(None, Fake.account, "private")
    from types import SimpleNamespace
    api.creds = SimpleNamespace(refresh_token="fake")
    monkeypatch.setattr(gmail, "connect", lambda: api)
    with pytest.raises(gmail.Problem):
        api.read("abc", body=True)
    api.access = "full"
    monkeypatch.setattr(api, "headers", lambda: {})
    raw = outbox.compose(api, **{k:v for k,v in FIELDS.items() if k!="request_id"})[0]
    def post(url, **kwargs):
        assert url.endswith("/messages/send") and not kwargs["allow_redirects"]
        assert base64.urlsafe_b64decode(kwargs["json"]["raw"]) == raw
        return httpx.Response(200, json={"id":"abc"}, request=httpx.Request("POST",url))
    monkeypatch.setattr(gmail.requests, "post", post)
    assert api.send(raw, None) == "abc"
    def get(path, **kw):
        if path == "messages":
            return {"messages":[dict(id="abc", threadId="t")]}
        return dict(id="abc", threadId="t", payload={"headers":[]}, labelIds=["SENT"],
                    raw=base64.urlsafe_b64encode(raw).decode())
    monkeypatch.setattr(api, "get", get)
    assert api.search("in:inbox","",10)["messages"][0]["id"] == "abc"
    assert "你好" in api.read("abc", body=True)["messages"][0]["body"]
    assert api.verify("abc","") == "abc"


async def check(streams):
    async with ClientSession(*streams[:2]) as client:
        await client.initialize()
        tools = (await client.list_tools()).tools
        assert len(tools) == 8
        for tool in tools:
            args = {"mail_triage":{"thread_id":"abc"}, "mail_cancel":{"draft_id":"fake"}, "mail_read":{"item_id":"abc"}, "mail_prepare":{"request_id":"q","body":"x"},
                    "mail_request_send":{"draft_id":"fake"}, "mail_send_status":{"operation_id":"fake"}}
            result = await client.call_tool(tool.name, args.get(tool.name, {}))
            assert not result.isError, result
            data = json.loads(result.content[0].text)
            assert data.get("reason",data.get("error")) == "LOGIN_REQUIRED", data


def test_stdio(tmp_path):
    async def run():
        params = StdioServerParameters(command=sys.executable, args=[SCRIPT],
            cwd=str(tmp_path), env={"LOCALAPPDATA":str(tmp_path)})
        async with stdio_client(params) as streams:
            await check(streams)
    asyncio.run(run())


def test_http(tmp_path):
    with socket.socket() as s:
        s.bind(("127.0.0.1",0))
        port = s.getsockname()[1]
    url = f"http://127.0.0.1:{port}/mcp"
    token = secrets.token_hex(32)
    proc = subprocess.Popen([sys.executable, SCRIPT, "http", "--port",str(port)],
        env=dict(os.environ, LOCALAPPDATA=str(tmp_path), MAILPILOT_HTTP_TOKEN=token),
        creationflags=subprocess.CREATE_NO_WINDOW)
    async def run():
        async with httpx.AsyncClient(trust_env=False) as client:
            for _ in range(40):
                try:
                    response = await client.get(url, timeout=.4)
                    break
                except (httpx.ConnectError, httpx.ConnectTimeout):
                    await asyncio.sleep(.1)
            assert response.status_code == 403
            client.headers["Authorization"] = "Bearer " + token
            assert (await client.get(url,headers={"Origin":"https://example.org"})).status_code == 403
            async with streamable_http_client(url, http_client=client) as streams:
                await check(streams)
    try:
        asyncio.run(run())
    finally:
        proc.terminate()
        proc.wait()

def test_cancel_before_click(box, monkeypatch):
    ident = box.prepare(**FIELDS)["draft_id"]
    box.transition(ident, "READY", "WAITING")
    def click(text):
        box.transition(ident, "WAITING", "CANCELLED")
        return True
    monkeypatch.setattr(outbox, "confirm", click)
    box.worker(ident)
    assert box.api.count == 0 and box.status(ident)["state"] == "CANCELLED"


def test_tool_contract(box, monkeypatch):
    monkeypatch.setattr(gmail, "connect", lambda: box.api)
    monkeypatch.setattr(mailpilot, "Outbox", lambda api: box)
    draft = mailpilot.mail_prepare("123", "你好", ["user@example.com"], "测试")
    assert draft["state"] == "READY"
    assert mailpilot.mail_cancel(draft["draft_id"])["state"] == "CANCELLED"
    assert mailpilot.mail_request_send(draft["draft_id"])["state"] == "CANCELLED"
    assert box.api.count == 0


def test_mock_self_test(box, monkeypatch, capsys):
    monkeypatch.setattr(gmail, "connect", lambda: box.api)
    monkeypatch.setattr(mailpilot, "Outbox", lambda api: box)
    monkeypatch.setattr(box.api, "get", lambda *a, **kw: dict(emailAddress=box.api.account, messages=[{}]), raising=False)
    mailpilot.self_test()
    assert "INBOX_VERIFIED" in capsys.readouterr().out and box.api.count == 1
