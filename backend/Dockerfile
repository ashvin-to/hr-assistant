FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.11.21 /uv /uvx /bin/

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy

COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev

COPY . .

EXPOSE 8000
# Bind to all interfaces inside the container (nginx reaches the API by service name).
ENV HOST=0.0.0.0
# One command in the container: migrate, seed on first boot, then serve.
CMD ["/app/scripts/start.sh"]
