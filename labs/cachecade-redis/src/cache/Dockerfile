# cachecade-redis / cache (also used by `metrics`) — the official Valkey image plus a seed step.
# Fictional data only.
#
# Valkey 9.1.3 (BSD-3-Clause, COPYING at the 9.1.3 tag), decision D1-9: a Redis-protocol server without
# Redis's RSALv2/SSPLv1/AGPLv3 question. 9.1.3 is the newest stable release at least two weeks old when
# pinned (2026-11-27). It includes the CVE-2025-49844/46817/46818/46819 fixes; it does not include
# CVE-2026-130822 (fixed in 9.1.4) — see CHANGELOG.md. The image declares no VOLUME.
FROM valkey/valkey:9.1.3-alpine@sha256:bf09d58e96d6b4524a15396b65b242bbe18beebbcc15a04d8ee75ddac62fae0b
COPY --chmod=0755 entrypoint.sh /usr/local/bin/cachecade-entrypoint
COPY --chmod=0755 health.sh /usr/local/bin/cachecade-health
COPY seed/ /opt/cachecade/
RUN chmod 0755 /opt/cachecade && chmod 0644 /opt/cachecade/*
USER 999:1000
EXPOSE 6379
# Replaces the image's `tini -- docker-entrypoint.sh`: tini as PID 1 would keep the flag in its environment.
ENTRYPOINT ["/usr/local/bin/cachecade-entrypoint"]
CMD ["valkey-server"]
