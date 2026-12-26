# Multi-stage Dockerfile for EEClass India Backend Service
# Security standards: Non-root user (appuser:1000), read-only root FS, healthcheck

FROM python:3.11-slim AS builder

WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    git \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

# Final runtime image
FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    libsndfile1 \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Create unprivileged non-root user (appuser:1000)
RUN groupadd -g 1000 appuser && \
    useradd -u 1000 -g appuser -s /bin/bash -m appuser

# Copy installed python wheels from builder
COPY --from=builder /root/.local /home/appuser/.local
ENV PATH=/home/appuser/.local/bin:$PATH
ENV PYTHONUNBUFFERED=1
ENV EECLASS_RECORDS_DIR=/app/records
ENV EECLASS_LOG_DIR=/app/logs

# Copy application source
COPY --chown=appuser:appuser . /app/backend

# Create runtime directories for records and logs with appropriate permissions
RUN mkdir -p /app/records/audit /app/logs /tmp && \
    chown -R appuser:appuser /app/records /app/logs /tmp

USER appuser:appuser

WORKDIR /app/backend/service

EXPOSE 5901

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:5901/health')" || exit 1

CMD ["python", "server.py"]
