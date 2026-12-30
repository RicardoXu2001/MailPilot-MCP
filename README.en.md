# MailPilot MCP

[中文说明](README.md)

Search Gmail, read conversations and prepare replies from an MCP client. Sending requires a click in a separate Windows preview. Gmail submission and verification of the SENT label are tracked separately.

## Quick start

Use Windows with Python 3.14, Tk, Git and an interactive desktop. In PowerShell run

~~~powershell
git clone https://github.com/RicardoXu2001/MailPilot-MCP.git
Set-Location MailPilot-MCP
py -3.14 -m venv .env314
.\.env314\Scripts\python.exe -m pip install -r requirements.txt
.\.env314\Scripts\python.exe mailpilot.py config
~~~

Enable the [Gmail API](https://console.cloud.google.com/apis/library/gmail.googleapis.com), configure consent and test users, then create a [Desktop OAuth client](https://console.cloud.google.com/auth/clients). Save its JSON outside the repository. Substitute its path below.

~~~powershell
.\.env314\Scripts\python.exe mailpilot.py login --client "C:\private\client.json" --access headers
.\.env314\Scripts\python.exe mailpilot.py health
~~~

Merge the generated configs/mcp.json into a client using mcpServers, configs/codex.toml into a TOML client or configs/vscode.json into a servers configuration. All use absolute paths. For Streamable HTTP set MAILPILOT_HTTP_TOKEN to a random alphanumeric secret of at least 32 characters, run the same script with the http argument and connect to http://127.0.0.1:18768/mcp with a Bearer header. Browser origins are rejected.

## Privacy and verification

Login requests gmail.readonly and gmail.send. The default private mode exposes inbox IDs only. The headers mode enables search, headers and reply targeting. The full mode also allows plain text bodies. All clients running as the same Windows user share this policy. Data returned to the client may reach its cloud model. Windows DPAPI protects credentials and pending drafts at rest. Only connect trusted clients.

Run the script with self-test to request one real message to yourself. Inspect the preview before confirming. SENT_VERIFIED confirms a Gmail Sent record. INBOX_VERIFIED confirms the matching inbox item. Never automatically resend an UNKNOWN operation. Use logout to remove local credentials and [Google account settings](https://myaccount.google.com/connections) to revoke access.

Run .\.env314\Scripts\python.exe -m pytest -q for isolated tests with simulated Gmail and local MCP clients. Live Gmail and individual host integrations require separate verification.

## Triage and replies

Copy the [mail-assistant skill directory](skills/mail-assistant/SKILL.md) into the host’s skills directory if supported. Other clients can call the tools directly. Semantic summaries and reply writing run in the host model.

1. Call mail_health, then mail_search. Group results by thread_id and follow next_cursor.
2. Call mail_triage with a thread_id. It reads metadata by default. With full access, set include_body to true for English and Chinese request, timing and risk signals. Matching sensitive sentences omit their excerpts. This heuristic can miss sensitive information.
3. Check coverage before drawing conclusions. The tool considers the latest ten messages, skips drafts and returns up to five signals per message. A next_sent_id indicates a subsequent outgoing message, which may answer only some questions. Use mail_read for supporting evidence.
4. Use mail_prepare with request_id, body and reply_to_id for a single-recipient reply. Inspect the draft. Use mail_cancel before replacing a draft. Only call mail_request_send when explicitly instructed. Confirm locally and query mail_send_status with the operation_id.

The current server handles one Gmail account and plain text. Attachments, HTML extraction and background sync are outside the current release.
