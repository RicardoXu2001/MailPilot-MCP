import json
import pytest

import gmail
import mailpilot
from triage import analyze, cues


def row(mid, text="", sent=False, draft=False):
    return dict(id=mid, headers={}, sent=sent, draft=draft, body=text,
                truncated=False, plain_text_available=True)


def test_partial_answer_and_draft():
    items = [row("a", "请周五发报告。清单做好了吗？"), row("b", "已发报告", sent=True),
             row("c", "还需提供清单。"), row("d", draft=True)]
    result = analyze(dict(messages=items, omitted_older=3), True)
    assert result["latest_received_id"] == "c"
    assert result["sent_after_latest_received"] is False
    assert result["activity"][0]["next_sent_id"] == "b"
    assert result["activity"][0]["signals"][0]["tags"] == ["request", "time_hint"]
    assert result["coverage"]["drafts_skipped"] == 1
    assert result["coverage"]["older_omitted"] == 3


def test_english_and_quotes():
    text = "Could you send it by Friday?\n> please resend\nOn Monday Alice wrote:\nPlease pay."
    result = list(cues(text))
    assert len(result) == 1 and result[0]["tags"] == ["request", "time_hint"]
    assert not list(cues("收到。\n在周一，王工写道：\n请回复"))


def test_sensitive_and_partial_coverage():
    msg = row("m", "请提供验证码 123456。" + "请回复。" * 6)
    msg["truncated"] = True
    result = analyze(dict(messages=[msg], omitted_older=0), True)
    assert "123456" not in json.dumps(result)
    assert result["coverage"]["partial_or_missing_text"] == ["m"]
    assert result["coverage"]["extra_signals"] == 2


@pytest.mark.parametrize("access,body", [("private", False), ("headers", True)])
def test_policy(monkeypatch, access, body):
    api = gmail.Gmail(None, "user@example.com", access)
    monkeypatch.setattr(gmail, "connect", lambda: api)
    assert mailpilot.mail_triage("tid", body)["error"] == "READ_POLICY_DENIED"


def test_headers_only(monkeypatch):
    api = gmail.Gmail(None, "user@example.com", "headers")
    monkeypatch.setattr(gmail, "connect", lambda: api)
    def get(path, **kw):
        assert path == "threads/tid" and kw["format"] == "metadata"
        return dict(messages=[dict(id=str(i), threadId="tid", internalDate=str(i),
                                   labelIds=["SENT"] if i == 11 else [],
                                   payload=dict(headers=[])) for i in reversed(range(12))])
    monkeypatch.setattr(api, "get", get)
    result = mailpilot.mail_triage("tid")
    assert result["sent_after_latest_received"] is True
    assert result["coverage"]["older_omitted"] == 2
    assert result["latest_received_id"] == "10"
    assert "signals" not in result["activity"][0]
