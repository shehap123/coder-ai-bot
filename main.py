
from flask import Flask, request, jsonify

import threading

from config import (
    ADMIN_USER_ID,
    WEBHOOK_SECRET,
    RENDER_EXTERNAL_URL,
    TELEGRAM_BOT_TOKEN
)

from gemini_service import ask_gemini

from telegram_service import (
    send_message,
    send_typing_action,
    send_chat_action
)

import requests


app = Flask(__name__)


import os
import time
import threading
import requests
import logging

RENDER_URL = os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/")


def keep_alive():
    """
    إرسال طلب إلى التطبيق كل 10 دقائق
    كمحاولة لتقليل احتمالية دخوله في وضع السكون.
    """

    while True:
        try:
            time.sleep(600)  # 10 دقائق

            if RENDER_URL:
                response = requests.get(
                    RENDER_URL,
                    timeout=30
                )

                logging.info(
                    "Keep Alive: status=%s",
                    response.status_code
                )

        except Exception as error:
            logging.warning(
                "Keep Alive failed: %s",
                error
            )


def start_keep_alive():
    if not RENDER_URL:
        logging.info("Keep Alive disabled: no Render URL.")
        return

    thread = threading.Thread(
        target=keep_alive,
        daemon=True
    )

    thread.start()

    logging.info("Keep Alive thread started.")

# --------------------------------------------------
# User identification
# --------------------------------------------------

def is_admin(user_id):

    try:
        return int(user_id) == ADMIN_USER_ID

    except (TypeError, ValueError):
        return False


# --------------------------------------------------
# Welcome messages
# --------------------------------------------------

def get_welcome_message(user):

    first_name = user.get("first_name", "صديقي")

    if is_admin(user.get("id")):

        return (
            f"أهلاً وسهلاً بك يا {first_name} 🌟\n\n"
            "نورت البوت يا مديرنا العزيز! 🤝\n"
            "أنا مساعدك البرمجي الذكي، وجاهز لمساعدتك "
            "في تجربة الأكواد وتطوير أفكارك.\n\n"
            "أرسل لي أي سؤال أو كود تريد مراجعته، "
            "ونبدأ العمل معاً 🚀"
        )

    return (
        f"مرحباً {first_name} 👋\n\n"
        "أهلاً بك في مساعد البرمجة الذكي 🤖\n"
        "يمكنك إرسال سؤال برمجي أو كود تريد شرحه "
        "أو رسالة خطأ تحتاج إلى حل.\n\n"
        "أنا هنا لمساعدتك!"
    )


# --------------------------------------------------
# Help messages
# --------------------------------------------------

def get_help_message(user_id):

    if is_admin(user_id):

        return (
            "يا أهلاً بمديرنا العزيز 🌟\n\n"
            "الأوامر المتاحة لك:\n"
            "/start - رسالة الترحيب\n"
            "/help - عرض المساعدة\n"
            "/about - معلومات عن البوت\n\n"
            "ويمكنك إرسال أي سؤال برمجي مباشرة."
        )

    return (
        "دليل استخدام البوت 📚\n\n"
        "/start - بدء استخدام البوت\n"
        "/help - عرض المساعدة\n"
        "/about - معلومات عن البوت\n\n"
        "أرسل سؤالك البرمجي مباشرة وسأساعدك."
    )


# --------------------------------------------------
# About
# --------------------------------------------------

def get_about_message(user_id):

    if is_admin(user_id):

        return (
            "يا مديرنا العزيز ❤️\n\n"
            "هذا هو مساعد البرمجة الذكي الخاص بك.\n"
            "يعمل باستخدام نماذج Gemini، "
            "مع نظام تبديل تلقائي بين المفاتيح والنماذج.\n\n"
            "شكراً لجهودك في تطوير المشروع 🚀"
        )

    return (
        "مساعد البرمجة الذكي 🤖\n\n"
        "بوت متخصص في مساعدة المستخدمين على:\n"
        "• تعلم البرمجة.\n"
        "• شرح الأكواد.\n"
        "• اكتشاف الأخطاء.\n"
        "• فهم المفاهيم التقنية.\n\n"
        "يستخدم نماذج الذكاء الاصطناعي من Google Gemini."
    )


# --------------------------------------------------
# Typing indicator
# --------------------------------------------------

def typing_indicator(chat_id, stop_event):

    while not stop_event.is_set():

        send_typing_action(chat_id)

        stop_event.wait(4)


# --------------------------------------------------
# Gemini request with typing indicator
# --------------------------------------------------

def process_question(chat_id, question):

    stop_event = threading.Event()

    typing_thread = threading.Thread(
        target=typing_indicator,
        args=(chat_id, stop_event),
        daemon=True
    )

    typing_thread.start()

    try:

        answer = ask_gemini(question)

    except Exception as error:

        print("Question Processing Error:", type(error).__name__)

        answer = (
            "عذراً، حدث خطأ أثناء معالجة طلبك. "
            "يرجى المحاولة مرة أخرى."
        )

    finally:

        stop_event.set()

        typing_thread.join(timeout=2)

    send_message(chat_id, answer)


# --------------------------------------------------
# Home route
# --------------------------------------------------

@app.route("/", methods=["GET"])
def home():

    return jsonify({
        "status": "running",
        "message": "Telegram AI Bot is working"
    })


# --------------------------------------------------
# Webhook route
# --------------------------------------------------

@app.route("/webhook", methods=["POST"])
def webhook():

    received_secret = request.headers.get(
        "X-Telegram-Bot-Api-Secret-Token"
    )

    if received_secret != WEBHOOK_SECRET:

        return jsonify({
            "error": "Unauthorized"
        }), 403

    data = request.get_json(silent=True) or {}

    message = data.get("message")

    if not message:

        return jsonify({
            "status": "ignored"
        }), 200

    chat = message.get("chat", {})

    user = message.get("from", {})

    chat_id = chat.get("id")

    user_id = user.get("id")

    text = message.get("text", "").strip()

    if not chat_id or not user_id or not text:

        return jsonify({
            "status": "ignored"
        }), 200

    # Welcome command
    if text == "/start":

        send_message(
            chat_id,
            get_welcome_message(user)
        )

        return jsonify({"status": "success"}), 200

    # Help command
    if text == "/help":

        send_message(
            chat_id,
            get_help_message(user_id)
        )

        return jsonify({"status": "success"}), 200

    # About command
    if text == "/about":

        send_message(
            chat_id,
            get_about_message(user_id)
        )

        return jsonify({"status": "success"}), 200

    # Regular programming question
    if text.startswith("/"):

        send_message(
            chat_id,
            "عذراً، هذا الأمر غير معروف. استخدم /help لعرض الأوامر."
        )

        return jsonify({"status": "success"}), 200

    # Start typing and process question
    process_question(chat_id, text)

    return jsonify({
        "status": "success"
    }), 200


# --------------------------------------------------
# Webhook registration
# --------------------------------------------------

def set_webhook():

    if not RENDER_EXTERNAL_URL:

        print(
            "RENDER_EXTERNAL_URL is not available yet."
        )

        return False

    webhook_url = (
        f"{RENDER_EXTERNAL_URL.rstrip('/')}/webhook"
    )

    telegram_url = (
        f"https://api.telegram.org/"
        f"bot{TELEGRAM_BOT_TOKEN}/setWebhook"
    )

    payload = {
        "url": webhook_url,
        "secret_token": WEBHOOK_SECRET
    }

    try:

        response = requests.post(
            telegram_url,
            json=payload,
            timeout=20
        )

        response.raise_for_status()

        result = response.json()

        print("Webhook registration result:", result.get("description"))

        return result.get("ok", False)

    except requests.RequestException as error:

        print(
            "Webhook Registration Error:",
            type(error).__name__
        )

        return False


# --------------------------------------------------
# Local development
# --------------------------------------------------

if __name__ == "__main__":
    start_keep_alive()
    app.run(
        host="0.0.0.0",
        port=5000,
        debug=False
    )
