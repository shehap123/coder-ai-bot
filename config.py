
import os
from dotenv import load_dotenv

load_dotenv()


def load_list(variable_name):
    value = os.getenv(variable_name, "")

    return [
        item.strip()
        for item in value.split(",")
        if item.strip()
    ]


# Telegram settings
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()

# Admin Telegram user ID
ADMIN_USER_ID = os.getenv("ADMIN_USER_ID", "").strip()

# Gemini settings
GEMINI_API_KEYS = load_list("GEMINI_API_KEYS")
GEMINI_MODELS = load_list("GEMINI_MODELS")

# Webhook settings
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "").strip()

RENDER_EXTERNAL_URL = os.getenv(
    "RENDER_EXTERNAL_URL", ""
).strip()


# Validate settings
if not TELEGRAM_BOT_TOKEN:
    raise ValueError("TELEGRAM_BOT_TOKEN is missing")

if not ADMIN_USER_ID.isdigit():
    raise ValueError("ADMIN_USER_ID must be a numeric Telegram user ID")

if not GEMINI_API_KEYS:
    raise ValueError("No Gemini API keys configured")

if not GEMINI_MODELS:
    raise ValueError("No Gemini models configured")

if not WEBHOOK_SECRET:
    raise ValueError("WEBHOOK_SECRET is missing")

if not (1 <= len(WEBHOOK_SECRET) <= 256):
    raise ValueError("WEBHOOK_SECRET length is invalid")

ADMIN_USER_ID = int(ADMIN_USER_ID)
