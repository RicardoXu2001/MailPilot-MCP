"""Read-only, evidence-based thread signals. No inference about completion."""
import re

REQUEST = re.compile(r"[?？]|请|麻烦|能否|需要你|务必|待办|\b(?:please|can you|could you|would you|action required)\b", re.I)
TIME = re.compile(r"今天|明天|后天|本周|下周|周[一二三四五六日天]|截止|前完成|"
                  r"\d{1,2}月\d{1,2}日|\d{4}-\d{2}-\d{2}|"
                  r"\b(?:by|before|due|deadline|today|tomorrow|eod|asap)\b", re.I)
RISK = re.compile(r"付款|汇款|转账|收款账号|验证码|密码|银行账户|"
                  r"\b(?:payment|wire transfer|bank account|password|verification code|otp)\b", re.I)
QUOTED = re.compile(r"^(-+\s*(original message|原始邮件|forwarded message)\s*-+|"
                    r"on .+ wrote:|在.+写道[：:]|发件人[：:]|from:\s)", re.I)


def cues(text):
    """Stop at common reply delimiters and ignore individually quoted lines."""
    for line in text.splitlines():
        line = line.strip()
        if QUOTED.match(line) or line == "--":
            break
        if not line or line.startswith(">"):
            continue
        for sentence in re.split(r"(?<=[。！？!?])|(?<=\.)\s+", line):
            sentence = sentence.strip()
            tags = [tag for tag, pattern in (("request", REQUEST), ("time_hint", TIME),
                                             ("sensitive", RISK)) if pattern.search(sentence)]
            if tags:
                yield dict(tags=tags, excerpt=None if "sensitive" in tags else sentence[:300],
                           clipped=len(sentence) > 300)


def analyze(page, include_body):
    rows = [row for row in page["messages"] if not row["draft"]]
    sent = None
    activity = []
    incomplete = []
    extra = 0
    for row in reversed(rows):
        item = dict(message_id=row["id"], date=row["headers"].get("date"),
                    direction="sent" if row["sent"] else "received")
        if row["sent"]:
            sent = row["id"]
        else:
            item["next_sent_id"] = sent
        if include_body:
            if row["truncated"] or not row["plain_text_available"]:
                incomplete.append(row["id"])
            matches = list(cues(row["body"]))
            extra += max(0, len(matches) - 5)
            item["signals"] = matches[:5]
        activity.append(item)
    latest = next((item for item in activity if item["direction"] == "received"), None)
    return dict(activity=activity[::-1], latest_received_id=latest and latest["message_id"],
                sent_after_latest_received=bool(latest["next_sent_id"]) if latest else None,
                coverage=dict(older_omitted=page["omitted_older"], bodies_requested=include_body,
                              drafts_skipped=len(page["messages"]) - len(rows),
                              partial_or_missing_text=incomplete, extra_signals=extra),
                note="Heuristics only. Check original messages for unanswered questions, owners and dates.")
