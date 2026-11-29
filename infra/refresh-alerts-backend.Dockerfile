# Offline code-only candidate. Verify this local tag's ID before building.
ARG BACKEND_RUNTIME_IMAGE=fa26ai42-backend:0.1.0
FROM ${BACKEND_RUNTIME_IMAGE}
COPY backend/pyproject.toml backend/uv.lock /tmp/alerts-dependency-contract/
RUN cmp /workspace/backend/pyproject.toml /tmp/alerts-dependency-contract/pyproject.toml \
    && cmp /workspace/backend/uv.lock /tmp/alerts-dependency-contract/uv.lock
COPY --chown=10001:10001 backend/src /workspace/backend/src
COPY --chown=10001:10001 backend/scripts /workspace/backend/scripts
COPY --chown=10001:10001 backend/migrations /workspace/backend/migrations
COPY --chown=10001:10001 backend/alembic.ini /workspace/backend/alembic.ini
COPY --chown=10001:10001 config /workspace/config
COPY --chown=10001:10001 docs/contracts /workspace/docs/contracts
