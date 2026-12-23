# app.py

import logging

from main import app, initialize_runtime


# =========================================================
# Logging
# =========================================================

logger = logging.getLogger(__name__)


# =========================================================
# Application Initialization
# =========================================================

try:
    initialize_runtime()
    logger.info("Telegram AI Bot application is ready.")

except Exception:
    logger.exception("Application initialization failed.")


# Gunicorn will use the Flask application named: app