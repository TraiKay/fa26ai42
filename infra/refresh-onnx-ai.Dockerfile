FROM fa26ai42-task04-policy:20261126

USER root

COPY ai-worker/pyproject.toml ai-worker/uv.lock /workspace/ai-worker/
COPY ai-worker/app /workspace/ai-worker/app

RUN uv sync --frozen --no-dev --no-install-project && \
    printf '%s\n' /workspace/ai-worker/.venv/lib/python3.12/site-packages/nvidia/*/lib > /etc/ld.so.conf.d/nvidia-pip.conf && \
    ldconfig

USER 10001:10001

