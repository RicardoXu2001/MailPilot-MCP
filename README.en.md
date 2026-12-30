# MailPilot MCP

[中文说明](README.md)

Search Gmail, read conversations and prepare replies from an MCP client. Sending requires a click in a separate Windows preview. Gmail submission and verification of the SENT label are tracked separately.

## Already connected?

Run `.\.env314\Scripts\python.exe mailpilot.py health` from the project root. If connected is true, reuse the saved login. **Every send still requires a local click**, including replies and self-tests. Changing read policy or granting host tool permissions does not disable the confirmation window.

## Quick start

Use Windows with Python 3.14, Tk, Git and an interactive desktop. In PowerShell run

~~~powershell
git clone https://github.com/RicardoXu2001/MailPilot-MCP.git
Set-Location MailPilot-MCP
py -3.14 -m venv .env314
.\.env314\Scripts\python.exe -m pip install -r requirements.txt
.\.env314\Scripts\python.exe mailpilot.py config
~~~

Create or select one Google Cloud project. Enable the [Gmail API](https://console.cloud.google.com/apis/library/gmail.googleapis.com), configure [consent](https://console.cloud.google.com/auth/branding) and add the actual Gmail account under [Audience → Test users](https://console.cloud.google.com/auth/audience) for External testing, then create a [Desktop OAuth client](https://console.cloud.google.com/auth/clients). Save its JSON outside the repository. Substitute its path below.

~~~powershell
.\.env314\Scripts\python.exe mailpilot.py login --client "C:\private\client.json" --access headers
.\.env314\Scripts\python.exe mailpilot.py health
~~~

Keep the console open. If Chrome does not open, copy the Google URL into your browser privately. The callback page only confirms receipt. Wait for Authorization saved, Gmail connected and a successful health check. Never post the URL, client JSON, callback or tokens. To change accounts or enable body analysis, repeat login with --access full and omit --resume.

## Connect a host

Merge the generated configs/mcp.json into a client using mcpServers, configs/codex.toml into a TOML client or configs/vscode.json into a servers configuration. All use absolute paths. For Streamable HTTP set MAILPILOT_HTTP_TOKEN to a random alphanumeric secret of at least 32 characters, run the same script with the http argument and connect to http://127.0.0.1:18768/mcp with a Bearer header. Browser origins are rejected.

After reloading the host, verify discovery of eight tools. Call mail_health and mail_search with limit 1, then mail_read with the returned message ID and body set to false. Use headers or full for this test.

## Privacy and verification

Login requests gmail.readonly and gmail.send. The default private mode exposes inbox IDs only. The headers mode enables search, headers and reply targeting. The full mode also allows plain text bodies. All clients running as the same Windows user share this policy. Data returned to the client may reach its cloud model. Windows DPAPI protects credentials and pending drafts at rest. Only connect trusted clients.

Run the script with self-test to request one real message to yourself. Inspect the preview before confirming. SENT_VERIFIED confirms a Gmail Sent record. INBOX_VERIFIED confirms the matching inbox item. Never automatically resend an UNKNOWN operation. Use logout to remove local credentials and [Google account settings](https://myaccount.google.com/connections) to revoke access.

Run .\.env314\Scripts\python.exe -m pytest -q for isolated tests with simulated Gmail and local MCP clients. A live MCP client test verified Gmail header retrieval and submission to an external address with a SENT record. Recipient delivery and individual host integrations require separate verification.

## Troubleshooting

- The data directory is selected by MAILPILOT_HOME, then an absolute path in configs/data-dir.txt, then %LOCALAPPDATA%\\MailPilot. If storage checks fail, choose a writable private directory outside the repository and use the same Windows account and location for login and the host. Restart the host after changes. Existing files are not migrated.
- If TOKEN_UNREACHABLE or TOKEN_EXCHANGE_INTERRUPTED appears before authorization is saved, check connectivity and proxy settings, then restart login with the client file. Keep TLS verification enabled.
- For PROFILE_PENDING or a connection failure after Authorization saved, run `.\.env314\Scripts\python.exe mailpilot.py login --resume` followed by health. The pending credentials are encrypted locally. If access was revoked, run a fresh login without --resume.
- If WAITING persists, check the desktop for the five-minute confirmation window. For ACCEPTED or UNKNOWN, check the original operation ID and Gmail Sent before considering any new draft.

## Unattended delivery roadmap

Scheduled delivery is not implemented. A future daily report could run under a revocable local policy specifying the sender, allowed recipients, template, data sources, schedule and daily limit. The scheduler would deduplicate by job and date, pause on uncertain outcomes and request confirmation for changes outside the policy. It would require a running machine, network and access to credentials. External Google apps in Testing that request these Gmail scopes normally receive refresh tokens expiring in [seven days](https://developers.google.com/identity/protocols/oauth2#expiration).

## Triage and replies

Copy the [mail-assistant skill directory](skills/mail-assistant/SKILL.md) into the host’s skills directory if supported. Other clients can call the tools directly. Semantic summaries and reply writing run in the host model.

1. Call mail_health, then mail_search. Group results by thread_id and follow next_cursor.
2. Call mail_triage with a thread_id. It reads metadata by default. With full access, set include_body to true for English and Chinese request, timing and risk signals. Matching sensitive sentences omit their excerpts. This heuristic can miss sensitive information.
3. Check coverage before drawing conclusions. The tool considers the latest ten messages, skips drafts and returns up to five signals per message. A next_sent_id indicates a subsequent outgoing message, which may answer only some questions. Use mail_read for supporting evidence.
4. Use mail_prepare with request_id, body and reply_to_id for a single-recipient reply. Inspect the draft. Use mail_cancel before replacing a draft. Only call mail_request_send when explicitly instructed. Confirm locally and query mail_send_status with the operation_id.

The current server handles one Gmail account and plain text. Attachments, HTML extraction and background sync are outside the current release.
