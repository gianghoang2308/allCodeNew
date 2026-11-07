# 1 container = frontend (React build) + backend (FastAPI). Database van o Supabase (DATABASE_URL).
# Build tu thu muc Admin/:  docker build -t zalo-admin .

# ---------- 1) Build frontend ----------
FROM node:20-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
# De trong -> frontend goi /api tren cung domain voi backend
ENV VITE_API_URL=""
RUN npm run build

# ---------- 2) Backend ----------
FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000 \
    FORWARDED_ALLOW_IPS="*" \
    TRUSTED_PROXY_HOPS=1
# FORWARDED_ALLOW_IPS="*": hostless dung proxy rieng, khong biet truoc IP -> tin header X-Forwarded-Proto.
# IP dung cho rate limit KHONG lay tu day ma tu ratelimit.client_ip (TRUSTED_PROXY_HOPS=1: lay IP do proxy ghi).
WORKDIR /app
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY backend/run.py ./
COPY --from=web /web/dist ./static

EXPOSE 8000
CMD ["python", "run.py"]
