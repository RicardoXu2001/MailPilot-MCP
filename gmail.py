import base64
import json
import os
import re
import uuid
from email import policy
from email.parser import BytesParser
from email.utils import getaddresses
from pathlib import Path

import requests
import win32crypt
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

HOME = Path(os.getenv("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "MailPilot"
AUTH = HOME / "gmail.dpapi"
SCOPES = ["https://www.googleapis.com/auth/gmail." + x for x in ("readonly", "send")]
API = "https://gmail.googleapis.com/gmail/v1/users/me/"


def seal(data):
    return win32crypt.CryptProtectData(data, "MailPilot", None, None, None, 1)


def unseal(data):
    return win32crypt.CryptUnprotectData(data, None, None, None, 1)[1]


class Problem(Exception):
    pass


def login(client_file, access):
    flow = InstalledAppFlow.from_client_secrets_file(
        client_file, SCOPES, autogenerate_code_verifier=True)
    if flow.client_type != "installed":
        raise Problem("DESKTOP_CLIENT_REQUIRED")
    creds = flow.run_local_server(host="127.0.0.1", port=0, timeout_seconds=300,
                                  prompt="consent", authorization_prompt_message=None)
    if not creds.refresh_token or not set(SCOPES) <= set(creds.granted_scopes or creds.scopes or []):
        raise Problem("AUTH_INCOMPLETE")
    account = Gmail(creds).get("profile")["emailAddress"]
    HOME.mkdir(parents=True, exist_ok=True)
    tmp = HOME / uuid.uuid4().hex
    tmp.write_bytes(seal(json.dumps(dict(account=account, access=access,
                                         creds=json.loads(creds.to_json()))).encode()))
    tmp.replace(AUTH)
    print("Gmail connected:", account, "Read policy:", access)


def connect():
    if not AUTH.exists():
        raise Problem("LOGIN_REQUIRED")
    info = json.loads(unseal(AUTH.read_bytes()))
    creds = Credentials.from_authorized_user_info(info["creds"], SCOPES)
    return Gmail(creds, info["account"], info["access"])


class Gmail:
    def __init__(self, creds, account=None, access="private"):
        self.creds, self.account, self.access = creds, account, access

    def headers(self):
        if not self.creds.valid:
            self.creds.refresh(Request())
        return {"Authorization": "Bearer " + self.creds.token}

    def get(self, path, **params):
        response = requests.get(API + path, headers=self.headers(), params=params,
                                timeout=15, allow_redirects=False)
        if response.status_code != 200:
            raise Problem("GMAIL_READ_" + str(response.status_code))
        return response.json()

    def send(self, raw, thread):
        current = connect()
        if (current.account != self.account or
                current.creds.refresh_token != self.creds.refresh_token):
            raise Problem("AUTH_CHANGED")
        data = {"raw": base64.urlsafe_b64encode(raw).decode()}
        if thread:
            data["threadId"] = thread
        # One POST only, including across redirects and token errors.
        response = requests.post(API + "messages/send", headers=self.headers(),
                                 json=data, timeout=25, allow_redirects=False)
        if response.status_code in (400, 401, 403, 404, 413, 429):
            raise Problem("GMAIL_REJECTED_" + str(response.status_code))
        response.raise_for_status()
        return response.json()["id"]

    def verify(self, mid, rfc):
        ids = [mid] if mid else [m["id"] for m in self.get(
            "messages", q="in:sent rfc822msgid:" + rfc, maxResults=5).get("messages", [])]
        for candidate in ids:
            msg = self.get("messages/" + candidate, format="metadata",
                           metadataHeaders=["Message-ID", "From"])
            headers = {h["name"].lower(): h["value"] for h in msg["payload"]["headers"]}
            if "SENT" in msg["labelIds"] and (mid or (
                    headers.get("message-id", "").strip() == rfc and
                    getaddresses([headers.get("from", "")])[0][1].lower() == self.account.lower())):
                return candidate

    def search(self, query, cursor, limit):
        if self.access == "private" and query != "in:inbox":
            raise Problem("PRIVATE_INBOX_ONLY")
        page = self.get("messages", q=query, pageToken=cursor or None, maxResults=limit)
        rows = []
        for m in page.get("messages", []):
            row = dict(id=m["id"], thread_id=m["threadId"])
            if self.access != "private":
                data = self.get("messages/" + m["id"], format="metadata",
                                metadataHeaders=["From", "Subject", "Date"])
                row["headers"] = {h["name"]: h["value"][:500] for h in data["payload"]["headers"]}
            rows.append(row)
        return dict(messages=rows, next_cursor=page.get("nextPageToken"))

    def read(self, item, thread=False, body=False):
        if not re.fullmatch("[a-zA-Z0-9_-]{1,128}", item):
            raise Problem("INVALID_ID")
        if self.access == "private" or (body and self.access != "full"):
            raise Problem("READ_POLICY_DENIED")
        path = ("threads/" if thread else "messages/") + item
        data = self.get(path, format="metadata",
                        metadataHeaders=["From", "To", "Reply-To", "Subject", "Date",
                                         "Message-ID", "References"])
        items = data["messages"] if thread else [data]
        if thread:
            items = sorted(items, key=lambda m: int(m.get("internalDate", 0)))
        out = []
        for m in items[-10:]:
            labels = m.get("labelIds", [])
            row = dict(id=m["id"], thread_id=m["threadId"],
                       sent="SENT" in labels, draft="DRAFT" in labels,
                       headers={h["name"].lower(): h["value"][:2000]
                                for h in m["payload"]["headers"]})
            if body and not row["draft"]:
                raw = self.get("messages/" + m["id"], format="raw")["raw"]
                message = BytesParser(policy=policy.default).parsebytes(
                    base64.urlsafe_b64decode(raw))
                part = message.get_body(preferencelist=("plain",))
                content = part.get_content() if part else ""
                row.update(body=content[:12000], truncated=len(content) > 12000,
                           plain_text_available=bool(part))
            out.append(row)
        return dict(messages=out, omitted_older=len(items) - len(out))
