"""Slack webhook + email (SMTP) notifications."""

import json
import smtplib
import urllib.request
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Optional

def _settings():
    from ..config import settings
    return settings



def notify_slack(text: str) -> str:
    url = _settings().slack_webhook_url
    if not url:
        return "Slack not configured (set SLACK_WEBHOOK_URL)"
    try:
        data = json.dumps({"text": text[:3000]}).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            return f"Slack OK ({resp.status})"
    except Exception as e:
        return f"Slack failed: {e}"


def notify_email(subject: str, body: str, to: Optional[str] = None) -> str:
    to = to or _settings().notify_email_to
    if not _settings().smtp_host or not to:
        return "Email not configured (set SMTP_* and NOTIFY_EMAIL_TO)"
    try:
        msg = MIMEMultipart()
        msg["From"] = _settings().smtp_from or _settings().smtp_user
        msg["To"] = to
        msg["Subject"] = subject
        msg.attach(MIMEText(body[:15000], "plain"))
        with smtplib.SMTP(_settings().smtp_host, _settings().smtp_port, timeout=15) as s:
            s.starttls()
            if _settings().smtp_user:
                s.login(_settings().smtp_user, _settings().smtp_password)
            s.send_message(msg)
        return f"Email sent to {to}"
    except Exception as e:
        return f"Email failed: {e}"


def notify_run_complete(problem: str, score: float, client_id: str = "", summary: str = "") -> dict:
    title = f"Apex Council complete (score {score:.2f})"
    if client_id:
        title += f" [{client_id}]"
    body = f"{title}\n\nProblem: {problem[:300]}\n\n{summary[:2000]}"
    return {
        "slack": notify_slack(f"*{title}*\n{problem[:200]}\nScore: {score:.2f}"),
        "email": notify_email(title, body),
    }
