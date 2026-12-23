# main.py

import logging
import threading
import time
import hmac
from collections import OrderedDict

import requests
from flask import Flask, request, jsonify

from config import (
    ADMIN_USER_ID,
    WEBHOOK_SECRET,
    RENDER_EXTERNAL_URL,
    TELEGRAM_BOT_TOKEN,
)

from gemini_service import ask_gemini

from telegram_service import (
    send_message,
    send_typing_action,
)


# =========================================================
# إعداد التطبيق والتسجيل
# =========================================================

app = Flask(__name__)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

logger = logging.getLogger(__name__)

TELEGRAM_API_URL = (
    f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}"
    if TELEGRAM_BOT_TOKEN
    else None
)

KEEP_ALIVE_INTERVAL = 600  # 10 دقائق
KEEP_ALIVE_TIMEOUT = 20

# منع تشغيل المهام أكثر من مرة داخل العملية الواحدة
_runtime_lock = threading.Lock()
_runtime_initialized = False

# منع معالجة التحديث نفسه أكثر من مرة داخل العملية الواحدة
_processed_updates = OrderedDict()
_processed_updates_lock = threading.Lock()
MAX_REMEMBERED_UPDATES = 5000


# =========================================================
# أدوات مساعدة
# =========================================================

def is_admin(user_id):
    """التحقق مما إذا كان المستخدم هو مدير البوت."""
    if ADMIN_USER_ID is None:
        return False

    return str(user_id) == str(ADMIN_USER_ID)


def get_welcome_message(user):
    """رسالة الترحيب."""
    first_name = "صديقي"

    if user:
        first_name = user.get("first_name") or first_name

    return (
        f"أهلاً بك {first_name} 👋\n\n"
        "أنا بوت ذكاء اصطناعي أستطيع مساعدتك في الإجابة "
        "عن الأسئلة وشرح المفاهيم وكتابة الأكواد.\n\n"
        "أرسل سؤالك مباشرة وسأحاول مساعدتك."
    )


def get_help_message(user_id):
    """رسالة المساعدة."""
    message = (
        "📚 **قائمة الأوامر**\n\n"
        "/start - بدء استخدام البوت\n"
        "/help - عرض المساعدة\n"
        "/about - معلومات عن البوت\n\n"
        "يمكنك أيضاً إرسال أي سؤال مباشرة."
    )

    if is_admin(user_id):
        message += (
            "\n\n👑 **صلاحيات المدير**\n"
            "أنت تستخدم الحساب الإداري للبوت."
        )

    return message


def get_about_message(user_id):
    """معلومات عن البوت."""
    return (
        "🤖 **حول البوت**\n\n"
        "بوت مساعد ذكي يعتمد على نماذج Gemini "
        "للإجابة عن الأسئلة والمساعدة في البرمجة "
        "والمهام المعرفية.\n\n"
        "تم تطوير البوت باستخدام Python وTelegram Bot API."
    )


def remember_update(update_id):
    """
    حفظ رقم التحديث لمنع تكرار معالجته.
    الحفظ هنا داخل ذاكرة العملية الحالية فقط.
    """
    if update_id is None:
        return True

    update_id = str(update_id)

    with _processed_updates_lock:
        if update_id in _processed_updates:
            return False

        _processed_updates[update_id] = True

        while len(_processed_updates) > MAX_REMEMBERED_UPDATES:
            _processed_updates.popitem(last=False)

    return True


# =========================================================
# Keep Alive
# =========================================================

def keep_alive():
    """
    إرسال طلب دوري إلى التطبيق لمحاولة تقليل احتمالية
    دخوله في وضع السكون على الاستضافة المجانية.

    هذه محاولة تجريبية وليست ضماناً لمنع السكون أو إعادة التشغيل.
    """
    base_url = (RENDER_EXTERNAL_URL or "").rstrip("/")

    if not base_url:
        logger.info("Keep Alive disabled: RENDER_EXTERNAL_URL is missing.")
        return

    health_url = f"{base_url}/"

    # ننتظر قبل أول طلب حتى يكتمل تشغيل التطبيق
    time.sleep(30)

    while True:
        try:
            response = requests.get(
                health_url,
                timeout=KEEP_ALIVE_TIMEOUT,
            )

            logger.info(
                "Keep Alive request completed. HTTP status: %s",
                response.status_code,
            )

        except requests.RequestException as error:
            logger.warning(
                "Keep Alive request failed: %s",
                type(error).__name__,
            )

        except Exception:
            logger.exception("Unexpected Keep Alive error.")

        time.sleep(KEEP_ALIVE_INTERVAL)


def start_keep_alive():
    """تشغيل خيط Keep Alive مرة واحدة داخل العملية الحالية."""
    if not RENDER_EXTERNAL_URL:
        logger.info("Keep Alive not started: no Render URL configured.")
        return

    thread = threading.Thread(
        target=keep_alive,
        name="render-keep-alive",
        daemon=True,
    )
    thread.start()

    logger.info("Keep Alive background thread started.")


# =========================================================
# Telegram typing indicator
# =========================================================

def typing_indicator(chat_id, stop_event):
    """
    إرسال مؤشر الكتابة أثناء انتظار إجابة Gemini.
    يفترض أن send_typing_action تستقبل chat_id فقط.
    """
    while not stop_event.is_set():
        try:
            send_typing_action(chat_id)
        except Exception:
            logger.exception("Failed to send typing action.")

        # الانتظار المتقطع يسمح بإيقاف المؤشر بسرعة
        if stop_event.wait(4):
            break


# =========================================================
# معالجة الأسئلة
# =========================================================

def process_question(chat_id, question):
    """إرسال السؤال إلى Gemini ثم إعادة الإجابة للمستخدم."""
    stop_event = threading.Event()

    typing_thread = threading.Thread(
        target=typing_indicator,
        args=(chat_id, stop_event),
        daemon=True,
    )

    typing_thread.start()

    try:
        answer = ask_gemini(question)

        if answer is None:
            answer = ""

        answer = str(answer).strip()

        if not answer:
            answer = "عذراً، لم أتمكن من الحصول على إجابة. حاول مرة أخرى."

        send_message(chat_id, answer)

    except Exception:
        logger.exception("Error while processing Gemini question.")

        try:
            send_message(
                chat_id,
                "حدث خطأ أثناء معالجة سؤالك. يرجى المحاولة مرة أخرى بعد قليل.",
            )
        except Exception:
            logger.exception("Failed to send error message to Telegram.")

    finally:
        stop_event.set()
        typing_thread.join(timeout=1)


# =========================================================
# معالجة تحديثات Telegram
# =========================================================

def process_telegram_update(update):
    """معالجة رسالة Telegram بعد استلام التحديث."""
    try:
        message = update.get("message")

        # تجاهل التحديثات التي لا تحتوي على رسالة عادية
        if not message:
            return

        chat = message.get("chat") or {}
        user = message.get("from") or {}

        chat_id = chat.get("id")
        user_id = user.get("id")
        text = message.get("text", "")

        if not chat_id or not user_id or not text:
            return

        text = text.strip()

        if not text:
            return

        # استخراج الأمر مع تجاهل اسم البوت الملحق بالأمر
        command = text.split()[0].split("@")[0].lower()

        if command == "/start":
            send_message(
                chat_id,
                get_welcome_message(user),
            )
            return

        if command == "/help":
            send_message(
                chat_id,
                get_help_message(user_id),
            )
            return

        if command == "/about":
            send_message(
                chat_id,
                get_about_message(user_id),
            )
            return

        # تجاهل الأوامر غير المعروفة
        if text.startswith("/"):
            send_message(
                chat_id,
                "الأمر غير معروف.\nاستخدم /help لعرض الأوامر المتاحة.",
            )
            return

        # معالجة السؤال بواسطة Gemini
        process_question(chat_id, text)

    except Exception:
        logger.exception("Failed to process Telegram update.")


# =========================================================
# Flask Routes
# =========================================================

@app.route("/", methods=["GET"])
def home():
    """مسار فحص حالة التطبيق."""
    return jsonify({
        "status": "running",
        "message": "Telegram AI Bot is working",
    }), 200


@app.route("/health", methods=["GET"])
def health():
    """مسار إضافي لفحص صحة الخدمة."""
    return jsonify({
        "status": "healthy",
    }), 200


@app.route("/webhook", methods=["POST"])
def webhook():
    """استقبال تحديثات Telegram والتحقق من سرية الطلب."""

    # التحقق من Webhook Secret إذا كان مضبوطاً
    if WEBHOOK_SECRET:
        received_secret = request.headers.get(
            "X-Telegram-Bot-Api-Secret-Token",
            "",
        )

        if not hmac.compare_digest(
            str(received_secret),
            str(WEBHOOK_SECRET),
        ):
            logger.warning("Rejected webhook request: invalid secret.")
            return jsonify({"error": "Unauthorized"}), 401

    update = request.get_json(silent=True)

    if not isinstance(update, dict):
        return jsonify({
            "status": "ignored",
            "reason": "Invalid JSON payload",
        }), 400

    update_id = update.get("update_id")

    # منع معالجة التحديث نفسه مرتين داخل العملية الحالية
    if not remember_update(update_id):
        return jsonify({
            "status": "ok",
            "message": "Duplicate update ignored",
        }), 200

    # معالجة التحديث في خيط مستقل حتى لا نؤخر استجابة Telegram
    worker = threading.Thread(
        target=process_telegram_update,
        args=(update,),
        name=f"telegram-update-{update_id}",
        daemon=True,
    )
    worker.start()

    return jsonify({
        "status": "ok",
    }), 200


# =========================================================
# Telegram Webhook Registration
# =========================================================

def set_webhook():
    """
    تسجيل Webhook لدى Telegram باستخدام رابط Render.

    Render يحدد RENDER_EXTERNAL_URL تلقائياً لخدمة الويب
    عند توفره في بيئة التشغيل.
    """
    if not TELEGRAM_BOT_TOKEN:
        logger.error("Webhook registration failed: TELEGRAM_BOT_TOKEN is missing.")
        return False

    if not RENDER_EXTERNAL_URL:
        logger.error("Webhook registration failed: RENDER_EXTERNAL_URL is missing.")
        return False

    if not WEBHOOK_SECRET:
        logger.warning(
            "WEBHOOK_SECRET is not configured. "
            "Webhook requests will not have secret-token verification."
        )

    webhook_url = (
        RENDER_EXTERNAL_URL.rstrip("/") + "/webhook"
    )

    api_url = f"{TELEGRAM_API_URL}/setWebhook"

    payload = {
        "url": webhook_url,
        "allowed_updates": ["message"],
    }

    if WEBHOOK_SECRET:
        payload["secret_token"] = WEBHOOK_SECRET

    try:
        response = requests.post(
            api_url,
            json=payload,
            timeout=20,
        )

        response.raise_for_status()

        result = response.json()

        if result.get("ok"):
            logger.info("Telegram Webhook registered successfully.")
            return True

        logger.error(
            "Telegram rejected Webhook registration: %s",
            result.get("description", "Unknown error"),
        )
        return False

    except requests.RequestException as error:
        logger.error(
            "Webhook registration request failed: %s",
            type(error).__name__,
        )
        return False

    except ValueError:
        logger.error("Telegram returned an invalid JSON response.")
        return False

    except Exception:
        logger.exception("Unexpected error during Webhook registration.")
        return False


# =========================================================
# Runtime Initialization
# =========================================================

def initialize_runtime():
    """
    تهيئة المهام التي يجب تشغيلها عند بدء التطبيق.
    تمنع التكرار داخل العملية الواحدة.
    """
    global _runtime_initialized

    with _runtime_lock:
        if _runtime_initialized:
            logger.info("Runtime is already initialized.")
            return

        _runtime_initialized = True

    start_keep_alive()

    webhook_registered = set_webhook()

    if webhook_registered:
        logger.info("Application initialization completed.")
    else:
        logger.warning(
            "Application started, but Webhook registration was not confirmed."
        )


# =========================================================
# Local Development
# =========================================================

if __name__ == "__main__":
    initialize_runtime()

    app.run(
        host="0.0.0.0",
        port=5000,
        debug=False,
        use_reloader=False,
    )