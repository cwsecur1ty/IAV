# syntax=docker/dockerfile:1
# iav-api: FastAPI + the built SPA + the docker CLI and compose plugin. Build context: the repo root.

# 1. The SPA (no Node at runtime).
FROM node:24-alpine@sha256:116b800c3754b440ee0aa3ed2f20f5bf3d99a554bfd9adeea09ea8017f6e85f5 AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

# 2. Docker CLI binaries, pinned by digest (docker 29.10.1, compose v5.8.0).
FROM docker:cli@sha256:4e60c31615e83523afbb59773b25d055c0da9edcd5f80a4c6a6eebad49de1a25 AS dockercli

# 3. Runtime.
FROM python:3.12-slim@sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY --from=dockercli /usr/local/bin/docker /usr/local/bin/docker
# Compose only. Deliberately NO docker-buildx: buildx's default builder creates a privileged container
# through the socket proxy even with BUILD=0 (spike d-5; CLAUDE.md invariant). CI asserts it's absent.
COPY --from=dockercli /usr/local/libexec/docker/cli-plugins/docker-compose /usr/local/libexec/docker/cli-plugins/docker-compose
COPY api/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --root-user-action=ignore --require-hashes -r /tmp/requirements.txt \
 && rm /tmp/requirements.txt \
 && mkdir -p /var/lib/iav /var/lib/iav-routes \
 && chown 10001:10001 /var/lib/iav /var/lib/iav-routes \
 && chmod 0700 /var/lib/iav
COPY api/iav_api /opt/iav/api/iav_api
COPY schemas/lab.v1.json /opt/iav/schemas/lab.v1.json
COPY schemas/vendor/finding.v1.schema.json /opt/iav/schemas/vendor/finding.v1.schema.json
# Lab definitions come only from the repo (D0-15 rule).
COPY labs /opt/iav/labs
COPY --from=web /web/dist /opt/iav/web
WORKDIR /opt/iav/api
USER 10001:10001
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn --factory iav_api.main:create_app --host \"$IAV_API_LISTEN\" --port 8000 --no-server-header"]
