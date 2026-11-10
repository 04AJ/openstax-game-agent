# The game server, the built web client, and Node.js (generated engines' screens are built
# with the web client's Vite at run time, so web/node_modules ships in the image too).
#
#   docker compose up --build        # then open http://127.0.0.1:8000
#
# Runtime state (the SQLite database, the library, pipeline runs) lives in /app/data, the
# default data folder (core/config.py); mount a volume there to keep it. A volume from before
# the GAME_AGENT_ rename keeps its founders.sqlite. Pass ANTHROPIC_API_KEY to enable the AI rival and the pipeline.

FROM node:22.11.0-bookworm-slim AS web
WORKDIR /app/web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM python:3.11.10-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
COPY --from=web /usr/local/bin/node /usr/local/bin/node
RUN useradd --create-home --uid 1000 app
WORKDIR /app

# Dependencies first, so code changes don't reinstall them.
COPY pyproject.toml ./
RUN mkdir core games server \
    && pip install ".[server,llm,extract]" \
    && pip uninstall -y openstax-game-agent \
    && rmdir core games server

COPY --chown=app:app . .
COPY --from=web --chown=app:app /app/web/node_modules web/node_modules
COPY --from=web --chown=app:app /app/web/dist web/dist
# Editable, so the code finds content/, packs/, and web/ beside it.
RUN pip install --no-deps -e . && mkdir -p data && chown app:app data

USER app
EXPOSE 8000
VOLUME ["/app/data"]
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/opponents', timeout=4)"
CMD ["python", "-m", "uvicorn", "server.main:app", "--host", "0.0.0.0", "--port", "8000"]
