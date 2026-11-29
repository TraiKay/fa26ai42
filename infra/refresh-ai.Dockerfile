# Local code refresh using an existing, verified dependency image.
# Clean installations continue to use ai-worker.Dockerfile through Compose.
ARG AI_RUNTIME_IMAGE=fa26ai42-ai-runtime:5a343e69beb8b2eecdacd87b20336ca9b64078fb8a8e3b7a76a3f851d562843a
FROM ${AI_RUNTIME_IMAGE}
USER root
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg=7:5.1.9-0+deb12u1
COPY ai-worker/pyproject.toml ai-worker/uv.lock /tmp/dependency-check/
RUN python -c "from pathlib import Path; base=Path('/workspace/ai-worker'); supplied=Path('/tmp/dependency-check'); assert all((base/name).read_bytes() == (supplied/name).read_bytes() for name in ('pyproject.toml', 'uv.lock')), 'Dependency files changed: use the full AI Dockerfile'"
COPY ai-worker/app /workspace/ai-worker/app
COPY config /workspace/config
COPY docs/contracts /workspace/docs/contracts
COPY infra/check_health.py /workspace/check_health.py
USER 10001:10001
