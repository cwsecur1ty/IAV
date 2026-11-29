# iav-sidecar: one per lab instance. TCP forwarder between Traefik (on iav-edge) and the lab's exposed
# services. Publishes nothing; binds to its own edge address; accepts only Traefik's edge address (D0-3).
FROM haproxy:3.4.8-alpine@sha256:8aa6458a9d22a8364a2d2ee9ce93de0cc4a2789e3cf63f0b44adc972863724d7
COPY --chmod=0555 entrypoint.sh /usr/local/bin/iav-sidecar-entrypoint
USER 99:99
ENTRYPOINT ["/usr/local/bin/iav-sidecar-entrypoint"]
