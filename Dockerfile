FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_PYTHON_DOWNLOADS=never PYTHONUNBUFFERED=1

# Dependencies first so source edits don't reinstall them. The default groups
# (Streamlit dashboard, torch) are not needed by the scheduled sync.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-default-groups --no-install-project

COPY README.md ./
COPY src ./src
RUN uv sync --frozen --no-default-groups

ENV PATH="/app/.venv/bin:$PATH"
CMD ["python", "-m", "moc_registry.deploy"]
