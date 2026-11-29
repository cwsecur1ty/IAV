#!/bin/sh
# Generates the HAProxy config from env, then execs HAProxy (TCP mode, one listener per exposed service).
# Inputs (set by the API's generated override):
#   IAV_EDGE_IP     this sidecar's static address on iav-edge (listeners bind here only)
#   IAV_TRAEFIK_IP  Traefik's static address on iav-edge (the only accepted source)
#   IAV_FORWARD     space-separated "<listen port>=<service>:<port>", e.g. "9000=web:8080 9001=cache:6379"
set -eu

edge="${IAV_EDGE_IP:?IAV_EDGE_IP is required}"
traefik="${IAV_TRAEFIK_IP:?IAV_TRAEFIK_IP is required}"
forward="${IAV_FORWARD:?IAV_FORWARD is required}"

is_ipv4() { case "$1" in *[!0-9.]*|'') return 1 ;; *.*.*.*) return 0 ;; *) return 1 ;; esac; }
is_ipv4 "$edge" || { echo "iav-sidecar: bad IAV_EDGE_IP" >&2; exit 64; }
is_ipv4 "$traefik" || { echo "iav-sidecar: bad IAV_TRAEFIK_IP" >&2; exit 64; }

cfg=/run/iav-sidecar/haproxy.cfg
{
  echo "global"
  echo "  log stdout format raw local0 info"
  echo "  maxconn 1024"
  echo "defaults"
  echo "  mode tcp"
  echo "  log global"
  echo "  option tcplog"
  echo "  option dontlognull"
  echo "  timeout connect 5s"
  echo "  timeout client 1h"
  echo "  timeout server 1h"
  echo "resolvers docker"
  echo "  nameserver dns 127.0.0.11:53"
  echo "  hold valid 5s"
  i=0
  for rule in $forward; do
    listen="${rule%%=*}"
    target="${rule#*=}"
    host="${target%%:*}"
    port="${target##*:}"
    case "$listen" in *[!0-9]*|'') echo "iav-sidecar: bad listen port in '$rule'" >&2; exit 64 ;; esac
    case "$port" in *[!0-9]*|'') echo "iav-sidecar: bad target port in '$rule'" >&2; exit 64 ;; esac
    case "$host" in *[!a-z0-9-]*|'') echo "iav-sidecar: bad target host in '$rule'" >&2; exit 64 ;; esac
    echo "listen fwd$i"
    echo "  bind $edge:$listen"
    echo "  tcp-request connection reject unless { src $traefik }"
    echo "  server s$i $host:$port resolvers docker init-addr last,libc,none"
    i=$((i + 1))
  done
  [ "$i" -gt 0 ] || { echo "iav-sidecar: IAV_FORWARD has no rules" >&2; exit 64; }
} > "$cfg"

haproxy -c -q -f "$cfg"
exec haproxy -db -f "$cfg"
