# syntax=docker/dockerfile:1
# Blender worker. Kept in its own image: bpy pins Python 3.13 and is GPL-3.0.
FROM python:3.13-slim-bookworm
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app UV_LINK_MODE=copy AIEA_WORKER=blender
RUN apt-get update && apt-get install -y --no-install-recommends \
      libgl1 libegl1 libglib2.0-0 libx11-6 libxi6 libxxf86vm1 libxfixes3 libxrender1 \
      libxkbcommon0 libsm6 libice6 libgomp1 libxext6 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements/blender.txt requirements/blender.txt
RUN --mount=type=cache,target=/root/.cache/uv uv pip install --system -r requirements/blender.txt
RUN python -c "import bpy; print('bpy', bpy.app.version_string)"
# Skies and plants for the perspective views (CC0, checked against the lock file). Outside /app, which development mounts over.
ENV AIEA_ASSETS=/opt/aiea-assets
COPY scripts/fetch_assets.py scripts/fetch_assets.py
COPY assets/library.lock.json assets/library.lock.json
RUN python scripts/fetch_assets.py
RUN useradd --create-home --uid 1000 app
COPY . .
USER app
CMD ["python", "-m", "scripts.run_blender_worker"]
