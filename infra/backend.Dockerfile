FROM ghcr.io/astral-sh/uv:0.9.10@sha256:29bd45092ea8902c0bbb7f0a338f0494a382b1f4b18355df5be270ade679ff1d AS uv
FROM python:3.12.14-slim-bookworm@sha256:392307d22300de8b5986851a12d9176dfc0fc073e65bf6523ebd7dcbeb23564e
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /workspace/backend
COPY backend/pyproject.toml backend/uv.lock backend/README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY backend/src ./src
COPY backend/scripts ./scripts
COPY backend/migrations ./migrations
COPY backend/alembic.ini .
COPY config /workspace/config
COPY docs/contracts /workspace/docs/contracts
COPY infra/check_health.py /workspace/check_health.py
RUN uv sync --frozen --no-dev --no-editable \
    && groupadd --gid 10001 app \
    && useradd --uid 10001 --gid 10001 --create-home app \
    && mkdir -p /workspace/media /workspace/backend/.runtime \
    && chown -R app:app /workspace/media /workspace/backend/.runtime
ENV PATH="/workspace/backend/.venv/bin:$PATH"
ENV PYTHONPATH=/workspace/backend/src
USER 10001:10001
CMD ["uvicorn", "fa26ai42_backend.asgi:app", "--host", "0.0.0.0", "--port", "8000"]
