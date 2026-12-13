FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /srv
COPY pyproject.toml uv.lock .python-version ./
COPY backend ./backend
COPY processing ./processing
COPY ml ./ml
COPY sensor_simulator ./sensor_simulator
COPY tools ./tools
RUN uv sync --frozen --no-dev --package kneepulse-backend
WORKDIR /srv/backend
EXPOSE 8000
CMD ["/srv/.venv/bin/uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
