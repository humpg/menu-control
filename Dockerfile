# ─── Build the web app ───
FROM node:20-slim AS web
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
# Vite writes to ../backend/static (see vite.config.js).
RUN mkdir -p ../backend && npm run build

# ─── The server ───
FROM python:3.11-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DATA_DIR=/data STATIC_DIR=/app/static
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY --from=web /build/backend/static ./static
EXPOSE 8080
# One worker on purpose: the rate limiters and the nightly copy live in
# memory and assume they see every request. Sync routes still run in a
# thread pool, so one slow upload doesn't hold up the TVs.
CMD ["gunicorn", "app.main:app", "-k", "uvicorn.workers.UvicornWorker", "-w", "1", \
     "-b", "0.0.0.0:8080", "--timeout", "60", "--access-logfile", "-"]
