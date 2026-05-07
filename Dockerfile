FROM python:3.11-slim

# Install BLAST+ binaries
RUN apt-get update && apt-get install -y --no-install-recommends \
    ncbi-blast+ \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python deps first (cached layer)
COPY pyproject.toml ./
RUN pip install --no-cache-dir ".[dev]" || pip install --no-cache-dir .

# Copy source
COPY src/ ./src/

# Install the package
RUN pip install --no-cache-dir -e .

# Cloud Run expects PORT env var; default to 8080
ENV PORT=8080
ENV PRIMERFORGE_LOG_LEVEL=INFO

EXPOSE 8080

CMD ["sh", "-c", "uvicorn primerforge.api:app --host 0.0.0.0 --port ${PORT} --timeout-keep-alive 3600"]
