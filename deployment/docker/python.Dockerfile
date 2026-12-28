# syntax=docker/dockerfile:1
# API and default worker image.
FROM python:3.12-slim-bookworm
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app UV_LINK_MODE=copy
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 curl \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
# base.txt for production; dev.txt adds the test tools.
ARG REQUIREMENTS=dev.txt
COPY requirements/ requirements/
RUN --mount=type=cache,target=/root/.cache/uv uv pip install --system -r requirements/${REQUIREMENTS}
RUN useradd --create-home --uid 1000 app
COPY . .
USER app
EXPOSE 8000
CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
