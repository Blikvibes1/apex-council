FROM python:3.12-slim

# Security: non-root user, minimal image
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 --shell /usr/sbin/nologin apex

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=apex:apex . .

RUN mkdir -p logs reports memory data \
    && chown -R apex:apex /app

USER apex

EXPOSE 8765

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD curl -fsS http://127.0.0.1:8765/ || exit 1

CMD ["python", "web.py"]
