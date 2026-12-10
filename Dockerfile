FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt \
    && groupadd --gid 10001 novadrop \
    && useradd --uid 10001 --gid novadrop --no-create-home --shell /usr/sbin/nologin novadrop \
    && mkdir -p /app/data \
    && chown -R novadrop:novadrop /app/data

COPY novadrop ./novadrop
COPY webapp ./webapp
COPY scripts ./scripts
COPY run.py pyproject.toml README.md ./

USER novadrop

EXPOSE 8080

HEALTHCHECK --interval=20s --timeout=4s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/healthz', timeout=3).read()" || exit 1

CMD ["python", "run.py"]
