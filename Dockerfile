FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN groupadd --gid 1000 cloudpilot \
    && useradd --uid 1000 --gid 1000 --create-home cloudpilot \
    && mkdir -p /app/data /app/logs \
    && chown -R 1000:1000 /app

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=1000:1000 src/ ./src/

USER 1000:1000

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)" || exit 1

CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
