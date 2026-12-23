
import requests

from config import TELEGRAM_BOT_TOKEN


TELEGRAM_API_URL = (
    f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}"
)


def send_chat_action(chat_id, action="typing"):

    url = f"{TELEGRAM_API_URL}/sendChatAction"

    try:

        response = requests.post(
            url,
            json={
                "chat_id": chat_id,
                "action": action
            },
            timeout=10
        )

        response.raise_for_status()

        return True

    except requests.RequestException as error:

        print("Chat Action Error:", type(error).__name__)

        return False


def send_typing_action(chat_id):

    return send_chat_action(chat_id, "typing")


def split_message(message, max_length=4000):

    """
    Split long messages into Telegram-safe chunks.
    """

    chunks = []

    while len(message) > max_length:

        split_at = message.rfind(
            "\n",
            0,
            max_length
        )

        if split_at < max_length // 2:
            split_at = max_length

        chunks.append(message[:split_at])

        message = message[split_at:].lstrip()

    if message:
        chunks.append(message)

    return chunks


def send_message(chat_id, message):

    url = f"{TELEGRAM_API_URL}/sendMessage"

    chunks = split_message(str(message))

    results = []

    for chunk in chunks:

        try:

            response = requests.post(
                url,
                json={
                    "chat_id": chat_id,
                    "text": chunk
                },
                timeout=20
            )

            response.raise_for_status()

            results.append(response.json())

        except requests.RequestException as error:

            print("Telegram Send Error:", type(error).__name__)

            return None

    return results
