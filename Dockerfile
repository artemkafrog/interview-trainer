FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /srv

# Dependencies first, so code changes do not invalidate this layer.
COPY pyproject.toml ./
RUN mkdir app && touch app/__init__.py \
    && pip install ".[dev]" \
    && pip uninstall -y interview-trainer \
    && rm -rf app build

COPY . .
RUN pip install --no-deps -e . \
    && useradd --create-home --uid 1000 appuser \
    && mkdir -p /data/uploads \
    && chown -R appuser /srv /data/uploads
USER appuser
