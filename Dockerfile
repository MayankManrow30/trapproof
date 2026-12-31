FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TRAPPROOF_HOST=0.0.0.0 \
    TRAPPROOF_PORT=8000 \
    TRAPPROOF_DATA_DIR=data

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt \
    && playwright install --with-deps chromium

COPY backend ./backend
COPY apps ./apps
COPY flows ./flows
COPY tests ./tests
COPY docs ./docs
COPY README.md LICENSE .env.example ./

RUN mkdir -p /app/data/artifacts

EXPOSE 8000

CMD ["sh", "-c", "uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
