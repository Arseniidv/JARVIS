FROM python:3.12-slim

WORKDIR /app
COPY requirements-api.txt .
RUN pip install --no-cache-dir -r requirements-api.txt
COPY tgbot ./tgbot

ENV PYTHONUNBUFFERED=1

CMD ["sh", "-c", "python -m tgbot.bot & uvicorn tgbot.api.app:app --host 0.0.0.0 --port ${PORT:-8000}"]
