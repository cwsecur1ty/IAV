# iav-edge: Traefik, file provider only. The only IAV container on a non-internal network and the only one
# that publishes host ports (CLAUDE.md). Static config is generated at start from env (entrypoint.sh), so the
# entrypoints can bind to Traefik's iav-front address and the TCP port range stays configurable.
FROM traefik:v3.8.0@sha256:00c9734983e74ae35a1fc18eaee9e9da13f3dde95c4e45b3b8c3b60e0dbd2d17
COPY --chmod=0555 entrypoint.sh /usr/local/bin/iav-edge-entrypoint
USER 65532:65532
ENTRYPOINT ["/usr/local/bin/iav-edge-entrypoint"]
