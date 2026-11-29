#!/bin/sh
# Generates Traefik's static configuration, then execs Traefik.
# Inputs (set by deploy/compose.yaml): IAV_EDGE_FRONT_IP, IAV_EDGE_APP_IP, IAV_PORT_FIRST, IAV_PORT_LAST.
set -eu

ip="${IAV_EDGE_FRONT_IP:?IAV_EDGE_FRONT_IP is required}"
app_ip="${IAV_EDGE_APP_IP:?IAV_EDGE_APP_IP is required}"
first="${IAV_PORT_FIRST:?IAV_PORT_FIRST is required}"
last="${IAV_PORT_LAST:?IAV_PORT_LAST is required}"

case "$ip" in *[!0-9.]*|'') echo "iav-edge: bad IAV_EDGE_FRONT_IP" >&2; exit 64 ;; esac
case "$app_ip" in *[!0-9.]*|'') echo "iav-edge: bad IAV_EDGE_APP_IP" >&2; exit 64 ;; esac
case "$first$last" in *[!0-9]*|'') echo "iav-edge: bad port range" >&2; exit 64 ;; esac
if [ "$first" -lt 1024 ] || [ "$last" -gt 65535 ] || [ "$first" -gt "$last" ] || [ $((last - first)) -ge 1000 ]; then
  echo "iav-edge: port range $first-$last out of bounds" >&2; exit 64
fi

cfg=/run/iav-edge/traefik.yml
{
  echo "global:"
  echo "  checkNewVersion: false"
  echo "  sendAnonymousUsage: false"
  echo "log:"
  echo "  level: INFO"
  echo "accessLog: {}"
  # Read-only API (no dashboard) on the "traefik" entrypoint, bound to the iav-app address: only iav-api is
  # on that network. The API reads it to confirm a route is loaded before it reports an instance ready.
  echo "api:"
  echo "  dashboard: false"
  echo "  insecure: true"
  echo "ping:"
  echo "  entryPoint: health"
  echo "providers:"
  echo "  providersThrottleDuration: 500ms"
  echo "  file:"
  echo "    directory: /etc/iav/routes"
  echo "    watch: true"
  echo "entryPoints:"
  # Every listener binds to the iav-front address only: nothing on iav-edge or iav-app can connect to
  # Traefik (spike v-10, v-11). "health" is container-local, for the healthcheck; "traefik" (the read-only
  # API) is on the iav-app address, which only iav-api shares.
  echo "  health:"
  echo "    address: \"127.0.0.1:8082\""
  echo "  traefik:"
  echo "    address: \"$app_ip:8081\""
  echo "  ui:"
  echo "    address: \"$ip:8470\""
  echo "  labs:"
  echo "    address: \"$ip:8080\""
  p="$first"
  while [ "$p" -le "$last" ]; do
    echo "  p$p:"
    echo "    address: \"$ip:$p\""
    p=$((p + 1))
  done
} > "$cfg"

exec traefik --configFile="$cfg"
