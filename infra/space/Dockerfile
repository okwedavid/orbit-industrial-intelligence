# ORBIT — single-container, card-free deployment image.
#
# Target: Hugging Face Spaces (Docker SDK, free CPU tier — no payment method
# required). Everything ORBIT needs lives in ONE container:
#
#   postgres 17 + pgvector   (embedded, data on a persistent volume)
#   ORBIT API   (FastAPI)    :8001, bound to 127.0.0.1 only
#   ORBIT web   (Next.js)    :7860, the only public port
#
# Hugging Face routes traffic to a single port (default 7860), so the web app
# is the front door and proxies `/api/*` to the API inside the same container.
# Nothing but the web UI is exposed.
#
# Why this exists: Render's free tier and GitHub Actions both require a payment
# method on file before they will run anything. This image needs none.

############################
# Stage 1 — build the web app
############################
FROM node:20-slim AS web

WORKDIR /build
ENV NEXT_TELEMETRY_DISABLED=1

COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci --no-audit --no-fund

COPY frontend ./
RUN npm run build

############################
# Stage 2 — runtime
############################
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DEBIAN_FRONTEND=noninteractive \
    NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1

# --- Postgres 17 + pgvector from the PGDG repository ---------------------
# Debian trixie (python:3.11-slim) ships postgresql-17, and PGDG builds a
# matching pgvector package, so the extension is guaranteed to be loadable by
# the server we actually run.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
         ca-certificates curl gnupg lsb-release \
    && install -d /usr/share/postgresql-common/pgdg \
    && curl -fsSL https://www.postgresql.org/media/keys/ACCC4CF8.asc \
         -o /usr/share/postgresql-common/pgdg/apt.postgresql.org.asc \
    && echo "deb [signed-by=/usr/share/postgresql-common/pgdg/apt.postgresql.org.asc] \
http://apt.postgresql.org/pub/repos/apt $(lsb_release -cs)-pgdg main" \
         > /etc/apt/sources.list.d/pgdg.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
         postgresql-17 postgresql-17-pgvector \
         libpq5 libglib2.0-0 libgl1 \
    && rm -rf /var/lib/apt/lists/*

# --- Node runtime for the Next.js standalone server ----------------------
COPY --from=web /usr/local/bin/node /usr/local/bin/node

# --- Python dependencies (mirrors infra/Dockerfile.api) -------------------
RUN pip install --no-cache-dir \
      "fastapi>=0.111" "uvicorn[standard]>=0.30" "sqlalchemy>=2.0" "alembic>=1.13" \
      "pydantic>=2.7" "pydantic-settings>=2.2" "psycopg[binary]>=3.1" "argon2-cffi>=23.1" \
      "pyjwt>=2.8" "python-multipart>=0.0.9" "pandas>=2.2" "numpy<2.2" "scikit-learn>=1.4" \
      "pypdf>=4.2" "reportlab>=4.1" "pillow>=10.3" "python-dotenv>=1.0" "structlog>=24.1" \
      "email-validator>=2.1" "opencv-python-headless>=4.9" "joblib>=1.4"

# --- Application code -----------------------------------------------------
WORKDIR /app
COPY backend /app/backend
COPY ml /app/ml

# The trained vision model must be present, or every inspection would return
# "unsupported". Fail the build loudly instead of shipping a broken demo.
RUN test -f /app/ml/artifacts/vision/msdd-cls-v1.joblib \
      || (echo "ERROR: ml/artifacts/vision/msdd-cls-v1.joblib missing." && exit 1)

# --- Built web app --------------------------------------------------------
COPY --from=web /build/.next/standalone /app/web
COPY --from=web /build/.next/static /app/web/.next/static
COPY --from=web /build/public /app/web/public

# --- Entrypoint -----------------------------------------------------------
COPY infra/space/start.sh /usr/local/bin/start.sh
RUN chmod +x /usr/local/bin/start.sh

# Hugging Face Spaces runs the container as uid 1000 and recommends a
# non-root user; `useradd` may find uid 1000 taken, so tolerate that.
RUN useradd -m -u 1000 orbit 2>/dev/null || true \
    && mkdir -p /data/pg /data/storage /data/artifacts \
    && chown -R 1000:1000 /data /app

# Postgres data lives on the persistent volume Hugging Face mounts at /data.
# Hugging Face renders a Space inside an iframe, so the app must permit framing
# (FRAME_ANCESTORS below). Without it the browser refuses to render the app and
# the visitor sees a blank pane even though the server answers 200.
ENV ORBIT_PGDATA=/data/pg \
    DATABASE_URL="postgresql+psycopg://orbit@127.0.0.1:5433/orbit" \
    STORAGE_ROOT=/data/storage \
    ML_ARTIFACTS_DIR=/app/ml/artifacts \
    ENVIRONMENT=production \
    DEMO_MODE=true \
    SEED_DEMO=true \
    COOKIE_SECURE=true \
    FRAME_ANCESTORS=* \
    PORT=7860 \
    WEB_PORT=7860 \
    API_PORT=8001

EXPOSE 7860

HEALTHCHECK --interval=30s --timeout=5s --start-period=120s --retries=5 \
  CMD python -c "import os,urllib.request,sys;sys.exit(0 if urllib.request.urlopen(f\"http://127.0.0.1:{os.environ.get('PORT','7860')}/login\").status==200 else 1)"

USER 1000

CMD ["/usr/local/bin/start.sh"]
