# Networking spike (throwaway, Phase 0)

Not product code. Nothing here is imported by IAV. It proves or disproves spike checks a–d from the Phase 0
kickoff on the local Docker engine; results go in [docs/environment.md](../../docs/environment.md) §3.

| Path | Role |
|---|---|
| `core/` | Stand-in control plane, first design: Traefik (file provider, `127.0.0.1:80`) + an API stub; networks `iavspike-front`, `iavspike-edge` (not internal, masquerade off) |
| `core-v2/` | Second design after run 1: edge network `internal`; Traefik publishes `127.0.0.1:80` **and** the TCP ports (TCP routers), entrypoints bound to its front address |
| `lab/compose.yaml` | Stand-in lab: one HTTP service, nothing security-related |
| `lab/override.yaml` | Stand-in for the API's generated override (first design): forced internal network, labels, limits, security options, a sidecar that publishes `127.0.0.1:<port>` |
| `lab/override-v2.yaml` | Same, for v2: the sidecar publishes nothing and joins the internal edge network |
| `check-a/` | A container only on an internal network, with a published port |
| `check-d/` | `tecnativa/docker-socket-proxy` with narrowed grants + a `docker:cli` container using `DOCKER_HOST=tcp://socket-proxy:2375` |
| `run-spike.ps1` | Run 1: checks a–d against the first design; logs to `results/`, prints PASS/FAIL, tears down |
| `run-spike-followup.ps1` | Follow-up: v2 (part v), build endpoints on the raw API (part g), minimal grants (part m) |
| `results/` | Real logs and CSVs from the runs on 2026-11-27 |

```powershell
# from the repo root, once `docker info` works (add Docker to PATH if the shell predates the install:
#   $env:Path = "$env:ProgramFiles\Docker\Docker\resources\bin;$env:Path")
.\spikes\networking\run-spike.ps1                     # first design (edge network with masquerade off)
.\spikes\networking\run-spike.ps1 -EdgeMasq true      # variant with masquerade on
.\spikes\networking\run-spike-followup.ps1            # v2 + build endpoints + minimal grants
.\spikes\networking\run-spike-followup.ps1 -Keep      # leave v2 running for a browser check, then:
.\spikes\networking\run-spike-followup.ps1 -TeardownOnly
```

Images are pulled by tag and their digests are recorded in the log (fine for a throwaway spike; the product
pins digests).

**Careful with `run-spike.ps1` check d-5:** the `docker:cli` image's default buildx builder is
`docker-container`, so the build probe makes it create a **privileged** `buildx_buildkit_default` container
through the proxy. Run 1's teardown missed it (name filter `iavspike*`; removed by hand, environment.md
§3.2); both runners' teardowns now remove `buildx_buildkit*` containers and volumes. The
`moby/buildkit:buildx-stable-1` image it pulls is left as cache.
