FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    APP_PROJECT_ROOT=/app

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg libgomp1 espeak-ng curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt requirements-api.txt requirements-voice.txt ./
RUN pip install --upgrade pip \
    && pip install -r requirements.txt -r requirements-api.txt -r requirements-voice.txt

COPY src ./src
COPY data/knowledge ./data/knowledge
COPY data/index ./data/index

RUN addgroup --system app && adduser --system --ingroup app app \
    && mkdir -p /home/app/.cache/huggingface \
    && chown -R app:app /app /home/app
USER app

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=45s --retries=3 \
  CMD curl --fail --silent http://127.0.0.1:8000/ready || exit 1

CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--proxy-headers"]
