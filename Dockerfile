# ---- builder: produce wheels for the app + all deps ----
# A C toolchain is needed here because primer3-py has no prebuilt wheel on some
# architectures (e.g. linux/arm64) and must be compiled from source. Keeping it in
# the builder stage means the runtime image never ships a compiler.
FROM python:3.11-slim AS builder
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*

# hatchling builds from src/, so the source must be present at build time.
COPY pyproject.toml ./
COPY src/ ./src/
RUN pip wheel --no-cache-dir --wheel-dir /wheels .

# ---- runtime: slim image with BLAST+, prebuilt wheels only (no compiler) ----
FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
    ncbi-blast+ \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY --from=builder /wheels /wheels
RUN pip install --no-cache-dir --no-index --find-links=/wheels primerforge \
    && rm -rf /wheels

# Cloud Run expects PORT env var; default to 8080
ENV PORT=8080
ENV PRIMERFORGE_LOG_LEVEL=INFO

EXPOSE 8080

CMD ["sh", "-c", "uvicorn primerforge.api:app --host 0.0.0.0 --port ${PORT} --timeout-keep-alive 3600"]
