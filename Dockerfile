# ── Stage 1: build ──────────────────────────────────────────────────────────
FROM python:3.12-slim AS builder

WORKDIR /app

# Install build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    git \
    && rm -rf /var/lib/apt/lists/*

# Copy only dependency files first (layer cache)
COPY pyproject.toml .

# Install all dependencies into a prefix directory
RUN pip install --upgrade pip && \
    pip install --prefix=/install -e "." --no-deps || true && \
    pip install --prefix=/install .


# ── Stage 2: runtime ────────────────────────────────────────────────────────
FROM python:3.12-slim AS runtime

WORKDIR /app

# Install git (required by GitPython at runtime)
RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    && rm -rf /var/lib/apt/lists/*

# Copy installed packages from builder
COPY --from=builder /install /usr/local

# Copy application source
COPY config/ ./config/
COPY src/    ./src/
COPY main.py .

# Create a non-root user for security
RUN useradd --create-home --shell /bin/bash sdlc
USER sdlc

# Default entry point — override EPIC_ID at runtime
ENTRYPOINT ["python", "main.py", "run"]
CMD ["--help"]
