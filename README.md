
# Telegram AI Programming Assistant

A Telegram bot that helps users with programming questions using Google Gemini API.

## Features

- Multiple Gemini API keys.
- Multiple Gemini models.
- Automatic API/model failover.
- Typing indicator while generating answers.
- Special friendly welcome for the bot administrator.
- Telegram Webhook integration.
- Flask application.
- Render deployment support.

## Technologies

- Python
- Flask
- Google Gemini API
- Telegram Bot API
- Gunicorn
- Render

## Local Installation

1. Clone the repository.

2. Create a virtual environment:

   python -m venv venv

3. Activate it on Windows:

   venv\Scripts\activate

4. Install dependencies:

   pip install -r requirements.txt

5. Create a .env file.

6. Add your Telegram and Gemini credentials.

7. Run the application:

   python main.py

## Render Deployment

Build Command:

pip install -r requirements.txt

Start Command:

gunicorn app:app --bind 0.0.0.0:$PORT

## Environment Variables

- TELEGRAM_BOT_TOKEN
- ADMIN_USER_ID
- GEMINI_API_KEYS
- GEMINI_MODELS
- WEBHOOK_SECRET

RENDER_EXTERNAL_URL is provided by Render for deployed services.

## Security

Never upload your .env file or API keys to GitHub.
