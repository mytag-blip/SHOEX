# SHOEX web app image (FastAPI + Jinja2 + scikit-learn models), for docker-compose.yml or any container host.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY . .

# run as an unprivileged user; uploads (review photos in development) need a writable folder
RUN useradd --create-home --uid 10001 shoex \
    && mkdir -p app/static/uploads \
    && chown -R shoex:shoex /app/app/static/uploads
USER shoex

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=4)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
