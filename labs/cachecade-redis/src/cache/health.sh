#!/bin/sh
# Healthy only once the seed snapshot (fixtures + flag) is loaded: the entrypoint writes this marker last.
# Password-protected roles set VALKEYCLI_AUTH in compose; valkey-cli reads it from the environment.
[ "$(valkey-cli --no-auth-warning GET cachecade:seeded 2>/dev/null)" = "1" ]
