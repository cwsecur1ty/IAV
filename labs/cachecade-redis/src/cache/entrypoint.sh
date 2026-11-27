#!/bin/sh
# cachecade-redis entrypoint for the `cache` and `metrics` services. Fictional data only.
#
# The server is Valkey (Redis-protocol, decision D1-9).
#
# Consume-and-scrub (docs/lab-format.md §5). Valkey can't be seeded before it runs, and it must end up as
# PID 1 without the flag in its environment, so:
#   1. a throwaway valkey-server (unix socket only, no TCP listener, no flag in its environment) starts,
#   2. it is seeded with the fixture data and, for `cache`, the flag (passed on stdin, never on argv),
#   3. it saves an RDB snapshot to /tmp/valkey and shuts down; this script reaps it,
#   4. the real server is exec'd as PID 1 with every IAV_FLAG_* removed and loads the snapshot.
# Nothing that holds the flag outlives this script. The healthcheck waits for the marker key written last,
# so "healthy" means the flag is in place.
set -eu

role="${CACHECADE_ROLE:-cache}"        # cache | metrics
dir=/tmp/valkey
sock="$dir/seed.sock"
seed="/opt/cachecade/seed-$role.redis"
[ -f "$seed" ] || { echo "cachecade: unknown CACHECADE_ROLE '$role'" >&2; exit 1; }

mkdir -p "$dir"
chmod 700 "$dir"

# `env -u NAME` for every IAV_FLAG_* variable (names are [A-Za-z0-9_], so word splitting is safe).
scrub=""
for name in $(env | sed -n 's/^\(IAV_FLAG_[A-Za-z0-9_]*\)=.*/\1/p'); do
    scrub="$scrub -u $name"
done

# The seeding server has no password; VALKEYCLI_AUTH (set for password-protected roles, REDISCLI_AUTH is its
# legacy alias) would make AUTH fail.
seed_cli() { env -u VALKEYCLI_AUTH -u REDISCLI_AUTH valkey-cli -s "$sock" "$@"; }

# shellcheck disable=SC2086
env $scrub valkey-server --port 0 --unixsocket "$sock" --unixsocketperm 700 \
    --dir "$dir" --dbfilename seed.rdb --save "" --appendonly no --loglevel warning &
seed_pid=$!

tries=0
until [ "$(seed_cli PING 2>/dev/null)" = "PONG" ]; do
    tries=$((tries + 1))
    if [ "$tries" -gt 100 ]; then
        echo "cachecade: seeding server did not start" >&2
        exit 1
    fi
    sleep 0.1
done

seed_cli < "$seed" > /dev/null
if [ "$role" = cache ]; then
    # printf is a shell builtin, so the flag never appears on any process's command line.
    printf '%s' "${IAV_FLAG_CACHE_SECRET:-(no flag injected)}" | seed_cli -x SET cachecade:dev:secret > /dev/null
    [ "$(seed_cli EXISTS cachecade:dev:secret)" = "1" ] || { echo "cachecade: seeding failed" >&2; exit 1; }
fi
seed_cli SET cachecade:seeded 1 > /dev/null
seed_cli SAVE > /dev/null
seed_cli SHUTDOWN NOSAVE > /dev/null 2>&1 || true
wait "$seed_pid" || true
rm -f "$sock"

# Later arguments win, so the snapshot location can't be overridden by the compose command.
# shellcheck disable=SC2086
exec env $scrub "$@" --dir "$dir" --dbfilename seed.rdb
