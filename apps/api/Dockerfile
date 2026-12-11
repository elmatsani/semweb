# Image API SEMWEB. Bangun dari akar repo:
#   docker build -f apps/api/Dockerfile -t semweb-api .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    SEMWEB_DATA_DIR=/data

RUN useradd --create-home --uid 10001 semweb \
    && mkdir -p /data && chown semweb:semweb /data

WORKDIR /app
COPY packages/engine /src/engine
COPY apps/api /app
RUN pip install /src/engine /app && rm -rf /src

USER semweb
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')"

# Satu worker: hasil analisis disimpan di memori proses. Bootstrapping tetap
# memakai semua core lewat process pool.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
