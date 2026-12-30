import hashlib
import json
import re
import sqlite3
import subprocess
import sys
import threading
import time
import uuid
from contextlib import contextmanager
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import getaddresses, make_msgid, formatdate
from pathlib import Path

from gmail import HOME, Problem, seal, unseal


def addresses(values):
    if len(values) > 30 or any(not re.fullmatch(
            r"[A-Za-z0-9._%+'=-]+@[A-Za-z0-9.-]+\.[a-zA-Z]{2,63}", a) for a in values):
        raise Problem("INVALID_ADDRESS")
    return ", ".join(values)


def compose(api, to, subject, body, cc, bcc, reply_to_id):
    msg = EmailMessage(policy=policy.SMTP)
    msg["From"] = api.account
    thread, warning = None, ""
    if reply_to_id:
        if to or cc or bcc or subject:
            raise Problem("REPLY_AUTO_TARGET_ONLY")
        original = api.read(reply_to_id)["messages"][0]
        h = original["headers"]
        targets = getaddresses([h.get("reply-to") or h["from"]])
        if len(targets) != 1 or not re.fullmatch(r"<[^<>\s]+>", h.get("message-id", "")):
            raise Problem("INVALID_REPLY_TARGET")
        to = [targets[0][1]]
        if h.get("reply-to"):
            warning = "注意：按 Reply-To 回复。原发件人 " + h["from"]
        thread, subject = original["thread_id"], h.get("subject", "")
        msg["In-Reply-To"] = h["message-id"]
        msg["References"] = (h.get("references", "") + " " + h["message-id"]).strip()
    if not to or not body.strip() or len(body) > 100000 or len(subject) > 500:
        raise Problem("INVALID_DRAFT")
    if re.search(r"[\r\n\x00]", subject) or re.search(
            r"[\x00-\x08\x0b-\x1f\u202a-\u202e\u2066-\u2069]", subject + warning + body.replace("\r\n", "\n")):
        raise Problem("INVALID_CHARACTERS")
    for name, values in (("To", to), ("Cc", cc), ("Bcc", bcc)):
        if values:
            msg[name] = addresses(values)
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=api.account.split("@")[1])
    msg.set_content(body, charset="utf-8")
    if any(a.split("@")[1].lower() != api.account.split("@")[1].lower() for a in to + cc + bcc):
        warning += "\n含不同域名的收件人"
    return msg.as_bytes(), thread, warning


def preview(raw, warning):
    msg = BytesParser(policy=policy.default).parsebytes(raw)
    fields = "\n".join(f"{k}: {msg.get(k, '-')}" for k in ("From", "To", "Cc", "Bcc", "Subject"))
    return warning + "\n" + fields + "\n\n" + msg.get_content()


def confirm(text):
    target = "--confirm" if getattr(sys, "frozen", False) else str(Path(__file__).with_name("confirm.py"))
    proc = subprocess.run([sys.executable, target],
                          input=text.encode(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          timeout=305, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if proc.returncode not in (0, 2):
        raise Problem("UI_UNAVAILABLE")
    return proc.returncode == 0


class Outbox:
    def __init__(self, api, home=HOME):
        self.api = api
        self.account = hashlib.sha256(api.account.encode()).hexdigest()
        home.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = home / "outbox.sqlite3"
        with self.db() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS drafts(
                id TEXT PRIMARY KEY, account TEXT, request TEXT, digest TEXT,
                payload BLOB, rfc TEXT, state TEXT, changed REAL, mid TEXT, reason TEXT,
                UNIQUE(account, request))""")
            now = time.time()
            db.execute("""UPDATE drafts SET state='EXPIRED', payload=NULL
                WHERE (state='WAITING' AND changed<?) OR (state='READY' AND changed<?)""",
                       (now - 300, now - 86400))
            db.execute("UPDATE drafts SET state='UNKNOWN' WHERE state='SUBMITTING' AND changed<?",
                       (now - 180,))
            db.execute("DELETE FROM drafts WHERE state IN ('SENT_VERIFIED','EXPIRED','CANCELLED','REJECTED') AND changed<?",
                       (now - 30 * 86400,))

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def row(self, ident):
        with self.db() as db:
            row = db.execute("SELECT * FROM drafts WHERE id=? AND account=?",
                             (ident, self.account)).fetchone()
        if not row:
            raise Problem("NOT_FOUND")
        return row

    def prepare(self, request_id, **fields):
        if not request_id.strip() or len(request_id) > 128:
            raise Problem("INVALID_REQUEST_ID")
        key = hashlib.sha256(request_id.encode()).hexdigest()
        digest = hashlib.sha256(json.dumps(fields, sort_keys=True).encode()).hexdigest()
        raw, thread, warning = compose(self.api, **fields)
        payload = seal(json.dumps([thread, warning]).encode() + b"\n" + raw)
        with self.db() as db:
            db.execute("INSERT OR IGNORE INTO drafts VALUES(?,?,?,?,?,?,'READY',?,NULL,NULL)",
                       (uuid.uuid4().hex, self.account, key, digest, payload,
                        str(BytesParser().parsebytes(raw)["Message-ID"]), time.time()))
            row = db.execute("SELECT * FROM drafts WHERE account=? AND request=?",
                             (self.account, key)).fetchone()
        if row["digest"] != digest:
            raise Problem("REQUEST_CONFLICT")
        result = dict(draft_id=row["id"], state=row["state"])
        if row["payload"] and row["state"] == "READY":
            frozen, _, note = self.decode(row)
            result["preview"] = preview(frozen, note)
        return result

    @staticmethod
    def decode(row):
        info, raw = unseal(row["payload"]).split(b"\n", 1)
        thread, note = json.loads(info)
        return raw, thread, note

    def transition(self, ident, old, new, mid=None, reason=None):
        with self.db() as db:
            now = time.time()
            deadline = {"READY": 86400, "WAITING": 300}.get(old)
            minimum = now - deadline if deadline and new in ("WAITING", "SUBMITTING") else 0
            return db.execute("""UPDATE drafts SET state=?, changed=?, mid=coalesce(?,mid),
                reason=?, payload=CASE WHEN ?='WAITING' THEN payload ELSE NULL END
                WHERE id=? AND account=? AND state=? AND changed>?""",
                (new, now, mid, reason, new, ident, self.account, old, minimum)).rowcount

    def request(self, ident):
        if self.transition(ident, "READY", "WAITING"):
            threading.Thread(target=self.worker, args=(ident,), daemon=True).start()
        return self.status(ident)

    def worker(self, ident):
        try:
            raw, thread, note = self.decode(self.row(ident))
            ok = confirm(preview(raw, note))
        except Exception:
            self.transition(ident, "WAITING", "CANCELLED", reason="UI_UNAVAILABLE")
            return
        if not ok:
            self.transition(ident, "WAITING", "CANCELLED")
            return
        if not self.transition(ident, "WAITING", "SUBMITTING"):
            return
        self.submit(ident, raw, thread)

    def submit(self, ident, raw, thread):
        """Only the caller that atomically claimed SUBMITTING may invoke this."""
        try:
            mid = self.api.send(raw, thread)
        except Problem as e:
            self.transition(ident, "SUBMITTING", "REJECTED", reason=str(e))
        except Exception:
            self.transition(ident, "SUBMITTING", "UNKNOWN")
        else:
            self.transition(ident, "SUBMITTING", "ACCEPTED", mid)
        return self.status(ident)

    def status(self, ident):
        row = self.row(ident)
        if row["state"] in ("ACCEPTED", "UNKNOWN"):
            try:
                mid = self.api.verify(row["mid"], row["rfc"])
            except Exception:
                mid = None
            if mid:
                self.transition(ident, row["state"], "SENT_VERIFIED", mid)
                row = self.row(ident)
        return dict(operation_id=ident, state=row["state"], gmail_id=row["mid"],
                    reason=row["reason"])
