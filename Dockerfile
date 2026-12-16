# Stage 1: Build the React + TypeScript + Tailwind frontend (Node 22 for Vite 8 compatibility)
FROM node:22-slim AS frontend-builder

WORKDIR /frontend

# Install from package.json directly so Linux native binaries (@tailwindcss/oxide, rollup) resolve cleanly
COPY frontend/package.json ./
RUN npm install --no-audit --no-fund

COPY frontend/ ./
RUN npm run build

# Stage 2: Lean Python 3.12 runtime serving FastAPI + static SPA (supports Render $PORT & default 7860)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# libgomp1 is required by z3-solver native shared libraries on slim Debian images
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd -m -u 1000 user

WORKDIR /app

COPY requirements-docker.txt ./
RUN pip install --no-cache-dir -r requirements-docker.txt

COPY --chown=user:user src/ ./src/
COPY --chown=user:user data/ ./data/
COPY --chown=user:user api.py ./api.py
COPY --from=frontend-builder --chown=user:user /frontend/dist ./frontend/dist

USER user

EXPOSE 7860

CMD ["sh", "-c", "uvicorn api:app --host 0.0.0.0 --port ${PORT:-7860}"]
