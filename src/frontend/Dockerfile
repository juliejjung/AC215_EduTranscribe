
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

RUN pip install --no-cache-dir uv==0.12.10

# install dependencies first so this layer is cached when only code changes
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-cache

COPY .streamlit ./.streamlit
COPY app.py ./
COPY landing_page.py ./
COPY core ./core
COPY pages ./pages
COPY mock_data ./mock_data
COPY assets ./assets

# run as a non-root user
RUN useradd --create-home appuser
RUN chmod -R a+rX /app/.streamlit /app/app.py /app/landing_page.py /app/core /app/pages /app/mock_data /app/assets
USER appuser

# mock data is used unless API_BASE_URL is set (e.g. -e API_BASE_URL=http://api:8000)
EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health')"]

CMD ["streamlit", "run", "app.py", \
     "--server.port=8501", \
     "--server.address=0.0.0.0", \
     "--server.headless=true", \
     "--browser.gatherUsageStats=false"]
