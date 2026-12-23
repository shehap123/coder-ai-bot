
from google import genai
from itertools import product
from threading import Lock

from config import GEMINI_API_KEYS, GEMINI_MODELS


SYSTEM_PROMPT = """
أنت مساعد ذكاء اصطناعي متخصص في البرمجة وتطوير البرمجيات.

مهامك:

1. شرح مفاهيم البرمجة بطريقة سهلة ومنظمة.
2. مساعدة المستخدم في اكتشاف الأخطاء البرمجية وحلها.
3. تقديم أمثلة عملية قابلة للتطبيق.
4. شرح الأكواد خطوة بخطوة.
5. دعم لغات البرمجة المختلفة.
6. المساعدة في تصميم قواعد البيانات وواجهات المستخدم وواجهات API.
7. استخدام اللغة العربية في الإجابة ما لم يطلب المستخدم لغة أخرى.

قواعد الإجابة:

- كن واضحاً ودقيقاً.
- استخدم أمثلة برمجية عند الحاجة.
- لا تدّعِ أنك اختبرت كوداً لم تختبره فعلياً.
- إذا كان السؤال خارج مجال البرمجة، وضح تخصصك بلطف.
"""


# Create all key/model combinations
API_COMBINATIONS = list(
    product(GEMINI_API_KEYS, GEMINI_MODELS)
)


# Rotate the starting combination between requests
current_index = 0
rotation_lock = Lock()


def get_start_index():

    global current_index

    with rotation_lock:

        start = current_index

        current_index = (
            current_index + 1
        ) % len(API_COMBINATIONS)

        return start


def get_error_status(error):

    """
    Extract HTTP status from Google SDK errors.
    """

    for attribute in ("code", "status_code"):

        value = getattr(error, attribute, None)

        if isinstance(value, int):
            return value

    response = getattr(error, "response", None)

    if response is not None:

        status = getattr(response, "status_code", None)

        if isinstance(status, int):
            return status

    return None


def is_retryable_error(error):

    status = get_error_status(error)

    message = str(error).lower()

    retryable_statuses = {
        401, 403, 404, 408,
        429, 500, 502, 503, 504
    }

    if status in retryable_statuses:
        return True

    retryable_messages = [
        "quota",
        "resource_exhausted",
        "rate limit",
        "rate_limit",
        "too many requests",
        "invalid api key",
        "api key not valid",
        "permission denied",
        "unauthorized",
        "model not found",
        "not found",
        "service unavailable",
        "internal server error",
        "overloaded",
        "deadline exceeded",
        "temporarily unavailable"
    ]

    return any(
        phrase in message
        for phrase in retryable_messages
    )


def ask_gemini(question):

    """
    Try available Gemini key/model combinations.
    """

    start_index = get_start_index()

    total = len(API_COMBINATIONS)

    last_error = None

    prompt = f"""
{SYSTEM_PROMPT}

سؤال المستخدم:

{question}
"""

    for attempt in range(total):

        index = (start_index + attempt) % total

        api_key, model = API_COMBINATIONS[index]

        try:

            print(
                f"Gemini attempt {attempt + 1}/{total}"
            )

            print(f"Model: {model}")

            client = genai.Client(
                api_key=api_key
            )

            response = client.models.generate_content(
                model=model,
                contents=prompt
            )

            answer = response.text

            if not answer:
                raise RuntimeError(
                    "Gemini returned an empty response"
                )

            print("Gemini request succeeded")

            return answer

        except Exception as error:

            last_error = error

            print(
                "Gemini error:",
                type(error).__name__,
                "Status:",
                get_error_status(error)
            )

            if not is_retryable_error(error):

                print("Non-retryable error. Stopping.")

                break

            print("Trying next key/model combination...")

    print("All Gemini combinations failed.")

    if last_error:
        print("Last error:", type(last_error).__name__)

    return (
        "عذراً، لم أتمكن من معالجة طلبك حالياً.\n"
        "تمت تجربة المفاتيح والنماذج المتاحة. "
        "يرجى المحاولة بعد قليل."
    )
