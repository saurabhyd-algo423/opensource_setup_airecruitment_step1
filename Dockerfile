FROM node:20-alpine AS frontend-builder

WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-fund --no-audit

COPY frontend/ ./
ARG VITE_API_BASE_URL=http://localhost:8000
ARG VITE_INTERVIEW_API=http://localhost:8000
ARG VITE_WEBSOCKET_URL=ws://localhost:8000/ws
ARG VITE_INTERVIEW_LINK=https://algo-interview-candidate.niceflower-8d4e931c.eastus.azurecontainerapps.io/
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
ENV VITE_INTERVIEW_API=$VITE_INTERVIEW_API
ENV VITE_WEBSOCKET_URL=$VITE_WEBSOCKET_URL
ENV VITE_INTERVIEW_LINK=$VITE_INTERVIEW_LINK
RUN npm run build

FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FRONTEND_DIST_DIR=/app/frontend/dist

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential libssl-dev libffi-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir --default-timeout=300 --retries=5 -r requirements.txt

COPY --from=frontend-builder /build/dist ./frontend/dist
COPY backend/app ./app

RUN useradd --create-home --uid 1000 appuser \
    && chown -R appuser:appuser /app
USER appuser

WORKDIR /app/app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/docs', timeout=5)" || exit 1

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
