from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from unittest.mock import Mock

import pytest

import automation as auto
import gmail
import mailpilot
import outbox

RULE = '''mode="trusted"
account="sender@example.com"
daily_limit=2
[[rules]]
to="reports@example.org"
subject_prefix="[Daily] "
'''
JOB = '''mode="auto"
account="sender@example.com"
[[jobs]]
name="report"
to="reports@example.org"
weekdays=[1,2,3,4,5]
at="18:00"
subject="Report {date}"
body="Report for {date}"
'''


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.setattr(auto, "PENDING", tmp_path/"pending")
    monkeypatch.setattr(auto, "current_time", lambda: datetime(2026, 12, 30, 18, 0))
    monkeypatch.setattr(outbox, "confirm", lambda _: pytest.fail("unexpected dialog"))
    api = Mock(account="sender@example.com")
    api.send.return_value = "mock"
    api.verify.return_value = "mock"
    box = outbox.Outbox(api, tmp_path)
    box.config = tmp_path/"automation.toml"
    box.config.write_text(RULE)
    return box


def draft(box, key="first", **changes):
    fields = dict(to=["reports@example.org"], subject="[Daily] status", body="done",
                  cc=[], bcc=[], reply_to_id="")
    return box.prepare(key, **(fields | changes))["draft_id"]


@pytest.mark.parametrize("changes", [
    dict(to=["other@example.org"]), dict(to=["reports@example.org","other@example.org"]),
    dict(subject="other"), dict(cc=["other@example.org"]), dict(bcc=["other@example.org"]),
    dict(body="请汇款"), dict(subject="[Daily] password")])
def test_disallowed(box, changes):
    ident = draft(box, **changes)
    with pytest.raises(gmail.Problem):
        auto.process(box, ident, execute=True)
    assert box.row(ident)["state"] == "READY"
    box.api.send.assert_not_called()


def test_fail_closed(box):
    ident = draft(box)
    box.config.unlink()
    assert auto.summary(box)["mode"] == "manual"
    for cfg in [None, 'mode="manual"', 'mode="auto"\naccount="wrong@example.org"',
                'mode="yes"', RULE+'typo=true', RULE.replace('limit=2','limit=0')]:
        if cfg:
            box.config.write_text(cfg)
        with pytest.raises(gmail.Problem):
            auto.process(box, ident, execute=True)
    box.api.send.assert_not_called()


def test_dry_run_and_global_limit(box):
    a = draft(box)
    assert auto.process(box, a)["state"] == "ELIGIBLE"
    box.api.send.assert_not_called()
    assert auto.process(box, a, execute=True)["state"] == "SENT_VERIFIED"
    with pytest.raises(gmail.Problem, match="DUPLICATE_TODAY"):
        auto.process(box, draft(box,"again"), execute=True)
    auto.process(box, draft(box, "b", body="b"), execute=True)
    with pytest.raises(gmail.Problem, match="DAILY_LIMIT"):
        auto.process(box, draft(box, "c", body="c"), execute=True)
    assert box.api.send.call_count == 2


def test_parallel_claim(box):
    ident = draft(box)
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(lambda _: auto.process(box, ident, execute=True), range(8)))
    box.api.send.assert_called_once()


def test_unknown_pauses_auto(box):
    box.api.send.side_effect = TimeoutError
    box.api.verify.return_value = None
    ident = draft(box)
    assert auto.process(box, ident, execute=True)["state"] == "UNKNOWN"
    assert auto.process(box, ident, execute=True)["state"] == "UNKNOWN"
    with pytest.raises(gmail.Problem, match="PREVIOUS_SEND_UNRESOLVED"):
        auto.process(box, draft(box,"next",body="next"), execute=True)
    box.api.send.assert_called_once()


def test_schedule(box, monkeypatch):
    box.config.write_text(JOB)
    result = auto.tick(box)[0]
    assert result["state"] == "ELIGIBLE"
    box.api.send.assert_not_called()
    with pytest.raises(gmail.Problem, match="NO_MATCHING_RULE"):
        auto.process(box, result["operation_id"], execute=True)
    for _ in range(3):
        assert auto.tick(box, True)[0]["state"] == "SENT_VERIFIED"
    box.api.send.assert_called_once()
    assert "2026-12-30" in outbox.preview(box.api.send.call_args.args[0], "")
    for dt in (datetime(2026,12,30,18,1), datetime(2027,1,2,18,0)):
        monkeypatch.setattr(auto,"current_time", lambda: dt)
        assert auto.tick(box, True) == []


def test_cloud_single_job_window(box, monkeypatch):
    box.config.write_text(JOB + 'grace_minutes=5\n' +
                          JOB[JOB.index("[[jobs]]"):].replace("report", "other"))
    with pytest.raises(gmail.Problem, match="JOB_NOT_AUTHORIZED"):
        auto.tick(box, True, only_job="missing")
    assert len(auto.tick(box, only_job="report")) == 1
    box.api.send.assert_not_called()
    for minute in (5, 5, 6):
        monkeypatch.setattr(auto, "current_time", lambda: datetime(2026,12,30,18,minute))
        result = auto.tick(box, True, only_job="report")
        assert [r["job"] for r in result] == (["report"] if minute == 5 else [])
    box.api.send.assert_called_once()


def test_policy_reload_and_cancel(box):
    ident = draft(box)
    assert auto.process(box, ident)["state"] == "ELIGIBLE"
    box.config.write_text('mode="manual"')
    with pytest.raises(gmail.Problem, match="MANUAL_ONLY"):
        auto.process(box, ident, execute=True)
    box.config.write_text(RULE)
    box.transition(ident, "READY", "CANCELLED")
    assert auto.process(box, ident, execute=True)["state"] == "CANCELLED"
    box.api.send.assert_not_called()
    assert mailpilot.mail_prepare("scheduled/report/today","x")["error"] == "RESERVED_REQUEST_ID"


def test_cached_refresh_is_bound_to_login(tmp_path, monkeypatch):
    import json
    from datetime import datetime, timedelta, timezone
    auth = tmp_path / "gmail.dpapi"
    monkeypatch.setattr(gmail, "AUTH", auth)
    credentials = gmail.Credentials("expired", refresh_token="mock", client_id="mock",
        client_secret="fake", token_uri=gmail.TOKEN_URL, scopes=gmail.SCOPES,
        expiry=datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=1))
    data = dict(account="test@example.com", access="headers", creds=json.loads(credentials.to_json()))
    gmail.save_encrypted(auth, data)

    def refresh(creds, request):
        creds.token = "new-token"
        creds.expiry = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=1)
    monkeypatch.setattr(gmail.Credentials, "refresh", refresh)
    assert not gmail.connect().creds.valid
    gmail.connect().headers()
    assert gmail.connect().creds.valid
    assert b"new-token" not in (tmp_path / "access.dpapi").read_bytes()
    gmail.save_encrypted(auth, dict(data, account="other@example.com"))
    assert not gmail.connect().creds.valid


def test_pending_blocks_auto(box, monkeypatch):
    monkeypatch.setattr(auto, "PENDING", box.config)
    with pytest.raises(gmail.Problem, match="PROFILE_PENDING"):
        auto.process(box, draft(box), execute=True)
    box.api.send.assert_not_called()


def test_unresolved_operations_visible(box):
    box.api.verify.return_value = None
    ident = draft(box)
    assert auto.process(box, ident, execute=True)["state"] == "ACCEPTED"
    assert auto.summary(box)["unresolved"] == [ident]
    box.api.verify.return_value = "verified"
    assert box.status(ident)["state"] == "SENT_VERIFIED"
    assert auto.summary(box)["unresolved"] == []


def test_worker_recovers_after_restart_without_resend(box):
    box.config.write_text(JOB)
    box.api.send.side_effect = TimeoutError
    box.api.verify.return_value = None
    first = auto.tick(box, True)[0]
    assert first["state"] == "UNKNOWN"
    restarted = outbox.Outbox(box.api, box.path.parent)
    assert auto.tick(restarted, True)[0]["state"] == "UNKNOWN"
    box.api.verify.return_value = "found"
    assert auto.tick(restarted, True)[0]["state"] == "SENT_VERIFIED"
    box.api.send.assert_called_once()
    records = auto.history(restarted)
    assert len(records) == 1 and records[0]["gmail_id"] == "found"
    assert records[0]["operation_id"] == first["operation_id"]
    assert "@" not in str(records)


def test_parallel_different_requests_one_slot(box):
    box.config.write_text(RULE.replace("daily_limit=2", "daily_limit=1"))
    ids = [draft(box, str(n), body=str(n)) for n in range(5)]
    def send(ident):
        try:
            return auto.process(outbox.Outbox(box.api, box.path.parent), ident,
                                execute=True)["state"]
        except gmail.Problem as e:
            return str(e)
    with ThreadPoolExecutor(5) as pool:
        results = list(pool.map(send, ids))
    assert results.count("SENT_VERIFIED") == 1
    assert set(results) <= {"SENT_VERIFIED", "DAILY_LIMIT", "PREVIOUS_SEND_UNRESOLVED"}
    box.api.send.assert_called_once()


def test_chinese_template_and_mode_change(box):
    box.config.write_text(JOB.replace("Report", "工作提醒"), encoding="utf-8")
    assert auto.tick(box, False)[0]["state"] == "ELIGIBLE"
    box.config.write_text('mode="manual"')
    assert not auto.tick(box, True)
    box.api.send.assert_not_called()
