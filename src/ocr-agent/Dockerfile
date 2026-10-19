
FROM python:3.13-slim

# Install uv
COPY --from=ghcr.io/astral-sh/uv:0.12.10 /uv /uvx /bin/

ENV UV_PYTHON_DOWNLOADS=0
ENV UV_LINK_MODE=copy

WORKDIR /workspace

# Copy workspace configuration
COPY pyproject.toml uv.lock README.md ./
COPY src/data-processor/pyproject.toml src/data-processor/pyproject.toml
COPY src/ocr-agent/pyproject.toml src/ocr-agent/pyproject.toml

# Copy OCR source code and tests
COPY src/ocr-agent/app/ src/ocr-agent/app/
COPY src/ocr-agent/tests/ src/ocr-agent/tests/

# Install OCR dependencies from workspace lockfile
RUN uv sync --frozen --package ocr-agent --group dev

WORKDIR /workspace/src/ocr-agent

# Default command: display pipeline instructions
EXPOSE 8001
CMD ["uv", "run", "--no-sync", "uvicorn", "app.api:app", "--host", "0.0.0.0", "--port", "8001"]
