import base64
import hashlib
import functools
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import uuid
import webbrowser
from email import policy
from email.parser import BytesParser
from email.utils import getaddresses
from pathlib import Path

import requests
import win32crypt
from google.auth.transport.requests import Request
from google.auth.exceptions import TransportError
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

HOME = Path(os.getenv("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "MailPilot"
_location = Path(__file__).resolve().parent / "configs" / "data-dir.txt"
if os.getenv("MAILPILOT_HOME"):
    HOME = Path(os.environ["MAILPILOT_HOME"])
elif _location.is_file():
    HOME = Path(_location.read_text(encoding="utf-8-sig").strip())
if not HOME.is_absolute():
    raise ValueError("MailPilot data directory must be absolute")
AUTH = HOME / "gmail.dpapi"
PENDING = HOME / "gmail-pending.dpapi"
SCOPES = ["https://www.googleapis.com/auth/gmail." + x for x in ("readonly", "send")]
API = "https://gmail.googleapis.com/gmail/v1/users/me/"
TOKEN_URL = "https://oauth2.googleapis.com/token"


def seal(data):
    return win32crypt.CryptProtectData(data, "MailPilot", None, None, None, 1)


def unseal(data):
    return win32crypt.CryptUnprotectData(data, None, None, None, 1)[1]


class Problem(Exception):
    pass


class TokenAdapter(requests.adapters.HTTPAdapter):
    """Check the same TLS connection without sending the single-use code."""

    def check(self, proxies):
        for attempt in range(4):
            try:
                probe = requests.Request("HEAD", TOKEN_URL).prepare()
                with super().send(probe, proxies=proxies, timeout=(4, 5)) as response:
                    response.content
                    if response.status_code in (200, 400, 404, 405):
                        return
            except requests.exceptions.SSLError:
                raise Problem("TOKEN_TLS_ERROR: check the HTTPS connection.")
            except (requests.ConnectionError, requests.Timeout):
                pass
            if attempt < 3:
                time.sleep(1 + attempt)
        raise Problem("TOKEN_UNREACHABLE: check network and proxy. No code submitted.")

    def send(self, request, **kwargs):
        if request.url != TOKEN_URL or request.method != "POST":
            raise Problem("UNEXPECTED_TOKEN_REQUEST")
        self.check(kwargs.get("proxies"))
        kwargs["timeout"] = (6, 20)
        try:
            response = super().send(request, **kwargs)
        except (requests.ConnectionError, requests.Timeout) as exc:
            raise Problem("TOKEN_EXCHANGE_INTERRUPTED: no token received. Start a new login.") from exc
        if response.is_redirect:
            response.close()
            raise Problem("UNEXPECTED_TOKEN_REDIRECT")
        return response


class LoginBrowser:
    def open(self, url, new=0, autoraise=True):
        if not url.startswith("https://accounts.google.com/"):
            raise Problem("INVALID_GOOGLE_AUTH_URL")
        if sys.stdout.isatty():
            print("If no tab opens, copy the entire URL into Chrome. Do not share it.\n",
                  url, flush=True)
        for root in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            if root not in os.environ:
                continue
            chrome = Path(os.environ[root]) / "Google/Chrome/Application/chrome.exe"
            if chrome.is_file():
                try:
                    subprocess.Popen([str(chrome), "--new-tab", url],
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL)
                    return True
                except OSError:
                    continue
        return webbrowser.open_new_tab(url)


def check_storage():
    try:
        HOME.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=HOME) as directory:
            probe = Path(directory) / "probe"
            probe.write_bytes(seal(b"MailPilot"))
            saved = probe.replace(Path(directory) / "probe.dpapi")
            if unseal(saved.read_bytes()) != b"MailPilot":
                raise Problem("STORAGE_CHECK_FAILED")
    except OSError as exc:
        raise Problem(f"STORAGE_CHECK_FAILED ({type(exc).__name__}) {HOME}") from exc


def save_encrypted(path, info):
    tmp = path.with_name(uuid.uuid4().hex)
    try:
        tmp.write_bytes(seal(json.dumps(info).encode()))
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def finish_login():
    info = json.loads(unseal(PENDING.read_bytes()))
    creds = Credentials.from_authorized_user_info(info["creds"], SCOPES)
    try:
        account = Gmail(creds).get("profile")["emailAddress"]
    except (requests.ConnectionError, requests.Timeout) as exc:
        raise Problem("PROFILE_NETWORK_ERROR: encrypted login saved. Retry with login --resume.") from exc
    info.update(account=account, creds=json.loads(creds.to_json()))
    save_encrypted(AUTH, info)
    PENDING.unlink(missing_ok=True)
    print("Gmail connected:", account, "Read policy:", info["access"])


def login(client_file, access, resume=False):
    check_storage()
    print("Encrypted storage check passed.", flush=True)
    if resume and PENDING.exists():
        print("Resuming saved authorization. No browser needed.", flush=True)
        return finish_login()
    if resume and AUTH.exists():
        print("Already authorized. Checking connection without a new login.", flush=True)
        return
    if not client_file:
        raise Problem("No pending login. Provide --client PATH.")
    flow = InstalledAppFlow.from_client_secrets_file(
        client_file, SCOPES, autogenerate_code_verifier=True)
    if flow.client_type != "installed":
        raise Problem("DESKTOP_CLIENT_REQUIRED")
    if flow.client_config["token_uri"] != TOKEN_URL:
        raise Problem("INVALID_GOOGLE_TOKEN_URL")
    adapter = TokenAdapter()
    flow.oauth2session.mount(TOKEN_URL, adapter)
    adapter.check(requests.utils.get_environ_proxies(TOKEN_URL))
    print("Google token endpoint reachable.", flush=True)
    webbrowser.register("mailpilot-login", None, LoginBrowser())
    creds = flow.run_local_server(host="127.0.0.1", port=0, timeout_seconds=300,
                                  browser="mailpilot-login",
                                  success_message="Google callback received. Check MailPilot in the terminal for the final login result.",
                                  prompt="consent", authorization_prompt_message=None)
    if not creds.refresh_token or not set(SCOPES) <= set(creds.granted_scopes or creds.scopes or []):
        raise Problem("AUTH_INCOMPLETE")
    save_encrypted(PENDING, dict(access=access, creds=json.loads(creds.to_json())))
    print("Authorization saved. Verifying Gmail connection...", flush=True)
    finish_login()


def connect():
    if not AUTH.exists():
        raise Problem("LOGIN_REQUIRED")
    blob = AUTH.read_bytes()
    info = json.loads(unseal(blob))
    binding = hashlib.sha256(blob).hexdigest()
    cache = AUTH.with_name("access.dpapi")
    if cache.exists():
        try:
            entry = json.loads(unseal(cache.read_bytes()))
            if entry["binding"] == binding:
                info["creds"].update(token=entry["token"], expiry=entry["expiry"])
        except Exception:
            pass  # A stale or unreadable access cache is disposable.
    creds = Credentials.from_authorized_user_info(info["creds"], SCOPES)
    api = Gmail(creds, info["account"], info["access"])
    api.binding = binding
    return api


class Gmail:
    def __init__(self, creds, account=None, access="private"):
        self.creds, self.account, self.access = creds, account, access
        self.binding = None

    def headers(self):
        if not self.creds.valid:
            with requests.Session() as session:
                refresh = functools.partial(Request(session=session), timeout=(5, 12))
                for attempt in range(3):
                    try:
                        self.creds.refresh(refresh)
                        break
                    except TransportError:
                        if attempt == 2:
                            raise Problem("TOKEN_REFRESH_NETWORK_ERROR") from None
                        time.sleep(1 + attempt)
            if self.binding and AUTH.exists():
                data = json.loads(self.creds.to_json())
                save_encrypted(AUTH.with_name("access.dpapi"), dict(
                    binding=self.binding, token=data["token"], expiry=data["expiry"]))
        return {"Authorization": "Bearer " + self.creds.token}

    def get(self, path, **params):
        attempts = 4 if path == "profile" else 1
        for attempt in range(attempts):
            try:
                response = requests.get(API + path, headers=self.headers(), params=params,
                                        timeout=15, allow_redirects=False)
                if response.status_code not in (502, 503, 504) or attempt == attempts - 1:
                    break
            except requests.exceptions.SSLError:
                raise
            except (requests.ConnectionError, requests.Timeout):
                if attempt == attempts - 1:
                    raise
            time.sleep(2 ** attempt)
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
