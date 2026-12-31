"""Opt-in local policy. Only the local scheduler can select scheduled rules."""
import time
import tomllib
from datetime import datetime
from email import policy
from email.parser import BytesParser
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from gmail import PENDING, Problem
from outbox import addresses
from triage import RISK


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Rule(Strict):
    to: str
    subject_prefix: str = Field(min_length=1, max_length=100)


class Job(Strict):
    name: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    to: str
    subject: str = Field(min_length=1, max_length=400)
    body: str = Field(min_length=1, max_length=20000)
    at: str = Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    weekdays: list[int] = Field(min_length=1, max_length=7)
    grace_minutes: int = Field(default=0, ge=0, le=15)


class Policy(Strict):
    mode: Literal["manual", "trusted", "auto"] = "manual"
    account: str = ""
    daily_limit: int = Field(default=1, ge=1, le=100)
    rules: list[Rule] = []
    jobs: list[Job] = []


def load_policy(box):
    if PENDING.exists():
        raise Problem("PROFILE_PENDING")
    path = box.path.parent / "automation.toml"
    try:
        cfg = Policy.model_validate(tomllib.loads(path.read_text(encoding="utf-8-sig")))
    except FileNotFoundError:
        return Policy()
    except (OSError, ValueError):
        raise Problem("INVALID_AUTOMATION_CONFIG") from None
    if cfg.mode != "manual" and cfg.account != box.api.account:
        raise Problem("POLICY_ACCOUNT_MISMATCH")
    for rule in cfg.rules + cfg.jobs:
        addresses([rule.to])
    if (len({j.name for j in cfg.jobs}) != len(cfg.jobs)
            or any(not r.subject_prefix.strip() for r in cfg.rules)
            or any(not 1 <= day <= 7 for job in cfg.jobs for day in job.weekdays)):
        raise Problem("INVALID_AUTOMATION_CONFIG")
    return cfg


def current_time():
    return datetime.now().astimezone()


def due(job, now):
    hour, minute = map(int, job.at.split(":"))
    delay = now.hour * 60 + now.minute - (hour * 60 + minute)
    return now.isoweekday() in job.weekdays and 0 <= delay <= job.grace_minutes


def summary(box):
    cfg = load_policy(box)
    with box.db() as db:
        unresolved = []
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='auto_log'").fetchone():
            unresolved = [row[0] for row in db.execute(
                """SELECT a.id FROM auto_log a JOIN drafts d ON a.id=d.id
                   WHERE a.account=? AND d.state IN ('SUBMITTING','ACCEPTED','UNKNOWN')""",
                (box.account,))]
    return dict(mode=cfg.mode, daily_limit=cfg.daily_limit if cfg.mode != "manual" else 0,
                trusted_rules=len(cfg.rules) if cfg.mode != "manual" else 0,
                scheduled_jobs=len(cfg.jobs) if cfg.mode == "auto" else 0,
                unresolved=unresolved, manual_confirmation=True)


def history(box):
    """Local audit without storing recipients, subjects or body text in the log."""
    with box.db() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='auto_log'").fetchone():
            return []
        return [dict(row) for row in db.execute(
            """SELECT a.day, a.id AS operation_id, d.state, d.reason, d.mid AS gmail_id
               FROM auto_log a JOIN drafts d ON d.id=a.id
               WHERE a.account=? ORDER BY a.rowid DESC LIMIT 30""", (box.account,))]


def eligibility(box, row, cfg, job, now):
    if cfg.mode == "manual":
        raise Problem("MANUAL_ONLY")
    raw, thread, _ = box.decode(row)
    msg = BytesParser(policy=policy.default).parsebytes(raw)
    if (thread or msg.get("In-Reply-To") or msg.get("Cc") or msg.get("Bcc")
            or msg.get_content_type() != "text/plain" or str(msg["From"]) != box.api.account
            or len(msg["To"].addresses) != 1 or msg["To"].defects):
        raise Problem("MANUAL_REVIEW_REQUIRED")
    to = str(msg["To"])
    subject = str(msg["Subject"])
    if RISK.search(subject + "\n" + msg.get_content()):
        raise Problem("MANUAL_REVIEW_REQUIRED")
    if job is None:
        if not any(to == r.to and subject.startswith(r.subject_prefix) for r in cfg.rules):
            raise Problem("NO_MATCHING_RULE")
    elif (cfg.mode != "auto" or job not in cfg.jobs or not due(job, now) or to != job.to):
        raise Problem("JOB_NOT_AUTHORIZED")
    return raw


def process(box, ident, *, execute=False, job=None):
    """Check policy, quota and deduplication together under a SQLite writer lock."""
    with box.db() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM drafts WHERE id=? AND account=?",
                         (ident, box.account)).fetchone()
        if not row:
            raise Problem("NOT_FOUND")
        if row["state"] != "READY":
            return dict(operation_id=ident, state=row["state"], submitted=False)
        if row["changed"] <= time.time() - 86400:
            raise Problem("DRAFT_EXPIRED")
        cfg = load_policy(box)
        now = current_time()
        raw = eligibility(box, row, cfg, job, now)
        day = now.date().isoformat()
        db.execute("""CREATE TABLE IF NOT EXISTS auto_log(
            id TEXT PRIMARY KEY, account TEXT, day TEXT, digest TEXT,
            UNIQUE(account,day,digest))""")
        db.execute("DELETE FROM auto_log WHERE id NOT IN (SELECT id FROM drafts)")
        if db.execute("""SELECT 1 FROM auto_log a JOIN drafts d ON a.id=d.id
                       WHERE a.account=? AND d.state IN ('SUBMITTING','ACCEPTED','UNKNOWN')""",
                      (box.account,)).fetchone():
            raise Problem("PREVIOUS_SEND_UNRESOLVED")
        used = db.execute("SELECT count(*) FROM auto_log WHERE account=? AND day=?",
                          (box.account, day)).fetchone()[0]
        digest = row["digest"]
        if db.execute("SELECT 1 FROM auto_log WHERE account=? AND day=? AND digest=?",
                      (box.account, day, digest)).fetchone():
            raise Problem("DUPLICATE_TODAY")
        if used >= cfg.daily_limit:
            raise Problem("DAILY_LIMIT")
        if execute is not True:
            return dict(operation_id=ident, state="ELIGIBLE", submitted=False,
                        remaining=cfg.daily_limit - used)
        db.execute("INSERT INTO auto_log VALUES(?,?,?,?)", (ident, box.account, day, digest))
        db.execute("""UPDATE drafts SET state='SUBMITTING', changed=?, payload=NULL
                      WHERE id=? AND state='READY'""", (time.time(), ident))
    return box.submit(ident, raw, None)


def tick(box, execute=False, *, only_job=None):
    cfg = load_policy(box)
    if only_job is not None and (cfg.mode != "auto" or not any(j.name == only_job for j in cfg.jobs)):
        raise Problem("JOB_NOT_AUTHORIZED")
    if cfg.mode != "auto":
        return []
    if execute:
        # Only reconcile an existing submission. Never repeat a POST after a crash.
        for ident in summary(box)["unresolved"]:
            state = box.status(ident)
            if state["state"] != "SENT_VERIFIED":
                return [state]
    now = current_time()
    date = now.date().isoformat()
    results = []
    for job in cfg.jobs:
        if only_job is not None and job.name != only_job:
            continue
        if not due(job, now):
            continue
        try:
            key = f"scheduled/{job.name}/{date}"
            draft = box.prepare(key, to=[job.to], subject=job.subject.replace("{date}", date),
                                body=job.body.replace("{date}", date), cc=[], bcc=[], reply_to_id="")
            result = process(box, draft["draft_id"], execute=execute, job=job)
        except Problem as error:
            result = dict(error=str(error))
        results.append(dict(job=job.name, **result))
    return results
