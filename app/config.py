import os
from dotenv import load_dotenv

load_dotenv()


def env(name: str, default: str = "") -> str:
    return os.getenv(name, default) or default


ELEVENLABS_API_KEY = env("ELEVENLABS_API_KEY")
TAVILY_API_KEY = env("TAVILY_API_KEY")
STAY22_API_KEY = env("STAY22_API_KEY")
STAY22_PARTNER_ID = env("STAY22_PARTNER_ID")

SLACK_WEBHOOK_URL = env("SLACK_WEBHOOK_URL")
SMTP_HOST = env("SMTP_HOST")
SMTP_PORT = env("SMTP_PORT")
SMTP_USER = env("SMTP_USER")
SMTP_PASSWORD = env("SMTP_PASSWORD")
ALERT_EMAIL_TO = env("ALERT_EMAIL_TO")

TWILIO_ACCOUNT_SID = env("TWILIO_ACCOUNT_SID")
TWILIO_AUTH_TOKEN = env("TWILIO_AUTH_TOKEN")
TWILIO_FROM_NUMBER = env("TWILIO_FROM_NUMBER")
ALERT_SMS_TO = env("ALERT_SMS_TO")

# Restaurant location, used for Stay22 nearby-options lookups.
RESTAURANT_LAT = float(env("RESTAURANT_LAT", "40.7484"))
RESTAURANT_LNG = float(env("RESTAURANT_LNG", "-73.9857"))

# Escalation thresholds for triggering the Stay22 guest-fallback card.
VIP_ALWAYS_ESCALATES = True
PORTION_ESCALATION_THRESHOLD = 6
