"""Alert fan-out: Slack / email / SMS. Persistence lives in the Rust engine."""
import smtplib
from email.mime.text import MIMEText

import requests

from app import config


def dispatch(alert: dict, channels: list[str]) -> list[str]:
    sent = []
    for channel in channels:
        if channel == "dashboard":
            sent.append("dashboard")
        elif channel == "slack":
            sent.append(_send_slack(alert))
        elif channel == "email":
            sent.append(_send_email(alert))
        elif channel == "sms":
            sent.append(_send_sms(alert))
    return sent


def _summary(alert: dict) -> str:
    return f"[{alert['severity'].upper()}] {alert['title']} — \"{alert['transcript']}\""


def _send_slack(alert: dict) -> str:
    if not config.SLACK_WEBHOOK_URL:
        return "slack (stub — no SLACK_WEBHOOK_URL configured)"
    try:
        requests.post(config.SLACK_WEBHOOK_URL, json={"text": _summary(alert)}, timeout=10)
        return "slack (sent)"
    except Exception as exc:  # noqa: BLE001
        return f"slack (failed: {exc})"


def _send_email(alert: dict) -> str:
    if not (config.SMTP_HOST and config.ALERT_EMAIL_TO):
        return "email (stub — SMTP not configured)"
    try:
        msg = MIMEText(_summary(alert))
        msg["Subject"] = "KitchenPulse alert"
        msg["From"] = config.SMTP_USER or "kitchenpulse@localhost"
        msg["To"] = config.ALERT_EMAIL_TO
        with smtplib.SMTP(config.SMTP_HOST, int(config.SMTP_PORT or 587)) as server:
            server.starttls()
            if config.SMTP_USER:
                server.login(config.SMTP_USER, config.SMTP_PASSWORD)
            server.sendmail(msg["From"], [config.ALERT_EMAIL_TO], msg.as_string())
        return "email (sent)"
    except Exception as exc:  # noqa: BLE001
        return f"email (failed: {exc})"


def _send_sms(alert: dict) -> str:
    if not (config.TWILIO_ACCOUNT_SID and config.ALERT_SMS_TO):
        return "sms (stub — Twilio not configured)"
    try:
        url = f"https://api.twilio.com/2010-04-01/Accounts/{config.TWILIO_ACCOUNT_SID}/Messages.json"
        requests.post(
            url,
            data={"From": config.TWILIO_FROM_NUMBER, "To": config.ALERT_SMS_TO, "Body": _summary(alert)},
            auth=(config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN),
            timeout=10,
        )
        return "sms (sent)"
    except Exception as exc:  # noqa: BLE001
        return f"sms (failed: {exc})"
