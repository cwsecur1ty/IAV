# cachecade-redis / cache (also used by `metrics`) — the official Redis image plus a seed step.
# Fictional data only.
#
# Redis 7.2.17 (BSD-3-Clause). Deliberately on the 7.2 line: Redis 7.4+ is RSALv2/SSPLv1 and 8.x adds
# AGPLv3 — moving off 7.2 is an open licence decision for Cameron. 7.2.17 includes the CVE-2025-49844 fix
# (fixed in 7.2.11), which the lab's banner decoy depends on.
FROM redis:7.2.17-alpine@sha256:2f66de68111e64c3927859f158f8e666066dae2b97d9f82770a6f37a5aa1c335
COPY --chmod=0755 entrypoint.sh /usr/local/bin/cachecade-entrypoint
COPY --chmod=0755 health.sh /usr/local/bin/cachecade-health
COPY seed/ /opt/cachecade/
RUN chmod 0755 /opt/cachecade && chmod 0644 /opt/cachecade/*
USER 999:1000
EXPOSE 6379
ENTRYPOINT ["/usr/local/bin/cachecade-entrypoint"]
CMD ["redis-server"]
