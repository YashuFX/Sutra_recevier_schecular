# One multi-stage image for every Python service (ARCHITECTURE section 9, RULES R6.2).
#   docker build -f infra/docker/service.Dockerfile --build-arg PACKAGE=srs .
# PACKAGE is a uv workspace member: srs (api, migrate, planner, rtcore) or srs-hwsim.
# Ported from DATS_Samay_Scheduler/infra/docker/service.Dockerfile (RULES R1.6): renamed to srs,
# without the PyQt console, the executor volume and the frontend workspace members.
# Base images are pinned by tag AND digest (RULES R6.2). hadolint cannot resolve an ARG used in
# FROM, so the references are literal; bump the digests on purpose, never by a moving tag.

FROM ghcr.io/astral-sh/uv:0.13.1@sha256:4a1f3666816dafadd20ceb71eac9a7d56d7ef30279f7d64048519ab901ada336 AS uv

FROM python:3.12-slim-bookworm@sha256:392307d22300de8b5986851a12d9176dfc0fc073e65bf6523ebd7dcbeb23564e AS build
ARG PACKAGE=srs
# Same uv as the host (P00 ASSUMPTION: uv 0.13.1); the venv lives outside the source tree.
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON=/usr/local/bin/python3.12 \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1
WORKDIR /src
# Layer 1: third-party dependencies only; changes when a pyproject or the lock changes.
COPY pyproject.toml uv.lock .python-version ./
COPY contracts/pyproject.toml contracts/pyproject.toml
COPY backend/pyproject.toml backend/pyproject.toml
COPY hwsim/pyproject.toml hwsim/pyproject.toml
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-editable --no-install-workspace --package "${PACKAGE}"
# Layer 2: our own packages, installed non-editable into the same venv.
COPY contracts/src contracts/src
COPY backend/src backend/src
COPY hwsim/src hwsim/src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-editable --package "${PACKAGE}"

FROM python:3.12-slim-bookworm@sha256:392307d22300de8b5986851a12d9176dfc0fc073e65bf6523ebd7dcbeb23564e AS runtime
ARG GIT_SHA=unknown
ARG BUILD_TIME_UTC=unknown
# No compiler, no uv, no source tree: only the venv. Bytecode is compiled at build time because
# the root filesystem is read-only at run time.
ENV PATH=/opt/venv/bin:${PATH} \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TZ=UTC \
    SRS_GIT_SHA=${GIT_SHA} \
    HEALTHCHECK_URL=http://127.0.0.1:8080/health/live
LABEL org.opencontainers.image.title="srs-scheduler-receiver" \
      org.opencontainers.image.revision="${GIT_SHA}" \
      org.opencontainers.image.created="${BUILD_TIME_UTC}"
RUN groupadd --gid 10001 srs \
    && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin srs
COPY --from=build /opt/venv /opt/venv
WORKDIR /app
# The one-shot `migrate` service runs `alembic upgrade head` from /app, and /health/ready reads
# the same script directory for the code head (settings.alembic_ini = ./alembic.ini).
COPY backend/alembic.ini alembic.ini
COPY backend/migrations migrations
USER 10001:10001
# Python's urllib: the slim base has no curl. Services without HTTP override this in compose.
HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen(os.environ['HEALTHCHECK_URL'], timeout=2)"]
CMD ["python", "--version"]
