FROM python:3.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN groupadd --gid 10001 rewind && \
    useradd --uid 10001 --gid 10001 --create-home --shell /bin/bash rewinduser && \
    mkdir -p /workspace /tmp/rewind_exec && \
    chown -R rewinduser:rewind /workspace /tmp/rewind_exec

RUN pip install --no-cache-dir pytest ruff

USER rewinduser
WORKDIR /workspace

CMD ["python", "--version"]
