FROM python:3.12-slim

WORKDIR /app

RUN pip install --no-cache-dir uv

COPY pyproject.toml uv.lock ./

COPY processor ./processor

RUN uv sync --frozen --no-dev

ENTRYPOINT [
    "uv",
    "run",
    "python",
    "-m",
    "processor.main"
]