FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
# libatomic1: Playwright's node driver needs it and the slim image does not have it
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 && rm -rf /var/lib/apt/lists/* \
 && pip install --no-cache-dir -r requirements.txt \
 && playwright install --with-deps chromium-headless-shell
COPY sync.py spotify.py login.py ./
# all state/cache files live in /data (mount ./data there); TZ can be overridden from compose/.env
ENV DATA_DIR=/data PYTHONIOENCODING=utf-8 PYTHONUNBUFFERED=1 TZ=UTC
CMD ["python", "sync.py"]
