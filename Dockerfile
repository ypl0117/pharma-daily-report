FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PHARMA_DAILY_CONFIG=/app/config/settings.json \
    PHARMA_DAILY_DATA_DIR=/app/data \
    PHARMA_DAILY_OUTPUT_DIR=/app/output \
    PHARMA_DAILY_CACHE_DIR=/app/data/cache

WORKDIR /app

COPY pyproject.toml requirements.txt README.md ./
COPY pharma_daily ./pharma_daily
COPY config ./config

RUN pip install --no-cache-dir .

VOLUME ["/app/data", "/app/output"]

ENTRYPOINT ["python", "-m", "pharma_daily"]
CMD ["run"]
