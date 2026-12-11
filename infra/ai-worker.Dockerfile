FROM ghcr.io/astral-sh/uv:0.9.10@sha256:29bd45092ea8902c0bbb7f0a338f0494a382b1f4b18355df5be270ade679ff1d AS uv
FROM python:3.12.14-slim-bookworm@sha256:392307d22300de8b5986851a12d9176dfc0fc073e65bf6523ebd7dcbeb23564e
COPY --from=uv /uv /usr/local/bin/uv
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgl1=1.6.0-1 libglib2.0-0=2.74.6-2+deb12u9 libgomp1=12.2.0-14+deb12u1 ffmpeg=7:5.1.9-0+deb12u1
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 PYTHONUNBUFFERED=1 \
    OPENCV_FFMPEG_THREADS=1 OPENCV_LOG_LEVEL=OFF OPENCV_FFMPEG_LOGLEVEL=-8 \
    YOLO_CONFIG_DIR=/tmp/ultralytics
WORKDIR /workspace/ai-worker
COPY ai-worker/pyproject.toml ai-worker/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY ai-worker/app ./app
COPY config /workspace/config
COPY docs/contracts /workspace/docs/contracts
COPY infra/check_health.py /workspace/check_health.py
RUN groupadd --gid 10001 app \
    && useradd --uid 10001 --gid 10001 --create-home app \
    && mkdir -p /workspace/media /workspace/ai-worker/.runtime \
    && chown -R app:app /workspace/media /workspace/ai-worker/.runtime
ENV PATH="/workspace/ai-worker/.venv/bin:$PATH"
USER 10001:10001
CMD ["python", "-m", "app.runtime"]
