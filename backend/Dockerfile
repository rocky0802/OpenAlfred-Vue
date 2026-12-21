# OpenAlfred Agent - Python Backend
FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONPATH=/app/src PATH=/app/.venv/bin:$PATH
RUN apt-get update && apt-get install -y --no-install-recommends build-essential curl portaudio19-dev nodejs && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.9.18 /uv /uvx /bin/
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --no-dev --no-install-project
COPY . .
RUN sed -i 's/\r$//' /app/server-entrypoint.sh \
    && uv sync --no-dev \
    && chmod +x /app/server-entrypoint.sh
CMD ["/app/server-entrypoint.sh"]
