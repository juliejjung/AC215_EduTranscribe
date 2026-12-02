
FROM python:3.12-slim

WORKDIR /app

# Tesseract reads printed student ID labels in the upload checks.
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr \
    && rm -rf /var/lib/apt/lists/*

# Install uv.
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Install backend dependencies.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev

# Copy FastAPI application.
COPY app ./app

# Default port for local use and Cloud Run.
ENV PORT=8080
EXPOSE 8080

# Cloud Run supplies PORT; Docker Compose can override it.
CMD ["sh", "-c", "exec uv run --no-sync uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]
