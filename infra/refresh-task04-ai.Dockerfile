# Reuse the verified Task 2 dependency image; this layer updates code/config only.
ARG AI_RUNTIME_IMAGE=fa26ai42-task02-media:20261125
FROM ${AI_RUNTIME_IMAGE}
COPY ai-worker/app /workspace/ai-worker/app
COPY config /workspace/config
COPY docs/contracts /workspace/docs/contracts
