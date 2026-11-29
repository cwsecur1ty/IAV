# Environment and networking spike

> **Lab renames (S3, 2026-11-28):** `cachecade-redis` (CacheCade) is now `joystash-redis` (Joystash) and
> `skyforge-ssrf` (Skyforge) is now `fogwick-ssrf` (Fogwick); see [phase-1c-review.md](phase-1c-review.md).
> The spike records below keep the names used at the time.

Status: **all spike checks run (a–e), schema check done (§4), addressing and ports checked for Phase 1 (§6), slice 1B spikes run (§7).** Docker Desktop wasn't installed when Phase 0
started (2026-11-26); Cameron installed it on 2026-11-27 and checks a–d ran the same morning, plus a follow-up
spike that tests fixes for two findings (§3.3). Every result below says which environment it came from.

## 1. Workstation

Recorded 2026-11-26 from PowerShell on the host.

| Item | Value |
|---|---|
| OS | Windows 11 Home, 10.0.26300 (build 26300) |
| CPU / RAM | Intel Core Ultra 7 255HX, 20 logical processors · 16 GB (16,508,395,520 bytes) |
| Shell | Windows PowerShell 5.1.26100.9818 (also Git Bash) |
| WSL | 2.7.12.0, kernel 6.18.33.2-2, default version 2, **no distributions installed** |
| Node / npm | v24.16.0 / 11.13.0 |
| Python | 3.12.10 (system install has no `jsonschema`/`PyYAML`; the schema check used a scratch venv, §4) |
| git / gh | 2.54.0.windows.1 / 2.103.3 |
| curl.exe | 8.22.0 (Schannel, WinIDN) |
| Browsers | Chrome 158.0.8127.37, Edge 158.0.4370.33 |
| Port 80 / 443 / 8080 / 49213 | No listeners (`Get-NetTCPConnection -State Listen`) |

## 2. Docker

Recorded 2026-11-27 from `docker version`, `docker compose version` and `docker info` on the host. Docker
Desktop wasn't installed when Phase 0 started (2026-11-26: no `docker.exe`, no `%LOCALAPPDATA%\Docker`, no
`docker-desktop` WSL distro); Cameron installed it on 2026-11-27.

| Item | Value |
|---|---|
| Docker Desktop | **4.100.1 (247138)**, WSL2 backend, context `desktop-linux` (`npipe://\\.\pipe\docker_cli`). The CLI wasn't on PATH in shells started before the install; it lives in `C:\Program Files\Docker\Docker\resources\bin` |
| Engine | **29.9.3** (API 1.56, minimum 1.40; go1.26.10), linux/amd64; containerd v2.4.2; runc 1.5.3; docker-init 0.19.0. IAV needs **28 or later** (`gateway_mode_ipv4: isolated`, push review F4; `iav up`/`doctor` check); the CI runner had 29.4.2 on 2026-11-29 |
| Client | 29.9.3 (windows/amd64) |
| Compose | **v5.7.1** (CLI plugin) |
| CPU / RAM allocated to Docker | **NCPU 20 · MemTotal 7.442 GiB** (host: 20 logical processors, 16 GB) |
| Runtimes | `io.containerd.runc.v2`, `nvidia`, `runc`; default `runc`. **No `runsc`** (gVisor) |
| Kernel / OS | 6.18.33.2-microsoft-standard-WSL2; "Docker Desktop"; cgroup v2 (`cgroupfs` driver) |
| Security options | `seccomp` (builtin profile), `cgroupns` |
| Storage / logging | `overlayfs` (containerd snapshotter); default logging driver `local` |
| Firewall backend | `iptables` |
| Proxy | Engine HTTP/HTTPS proxy `http.docker.internal:3128` (Docker Desktop's internal proxy); No Proxy `hubproxy.docker.internal`. The spike probes whether lab containers can reach it (a-7, c-14, c-i5) |
| State at install | 0 containers, 0 images |

## 3. Spike results

Spike files: `spikes/networking/` (throwaway). Runner: `.\spikes\networking\run-spike.ps1` logs every command
and its real output to `spikes/networking/results/spike-<timestamp>.log` and a CSV, prints a PASS/FAIL table,
then tears everything down.

| Check | What | Result | Evidence |
|---|---|---|---|
| a | Container on an `internal: true` network has no egress; a port published from it isn't reachable from the host | **PASS** — no egress by IP, DNS or Docker Desktop's HTTP proxy; no host route; Docker doesn't even bind the published port (a-0…a-8) | §3.2 |
| b | Sidecar pattern: target on `127.0.0.1:<port>`, on `http://<slug>.iav.localhost` via Traefik, and still no egress | **PASS** (b-0…b-7; Chrome on v2). **Finding:** the *sidecar's* edge network still had egress with masquerade off (b-8, c-i5, c-i6), so the edge design changed to **v2** (edge `internal`, Traefik publishes every host port), which passes (v-0…v-19) | §3.2, §3.3 |
| c | From inside instance A: instance B, the edge proxy and the API are unreachable | **PASS** (c-0…c-14, c-dns-*). Informational: a compromised sidecar could reach Traefik, other sidecars, the internet and the host in the first design (c-i1…c-i6); v2 leaves only sidecar↔sidecar (v-14) | §3.2, §3.3 |
| d | Compose CLI in a container works through the socket proxy with only the listed sections | **PASS** — config, `up -d --wait`, exec and `down -v` through the proxy; SYSTEM/PLUGINS 403 (d-0…d-9). **d-5 was a false pass**: the build wasn't refused, buildx ran it in a *privileged* BuildKit container it created through the proxy and it failed only on DNS; re-tested on the raw API (g-1…g-3 PASS). Minimal grant set measured (d-min, m-1…m-8) | §3.2, §3.3 |
| e | `*.iav.localhost` resolves to loopback in the browser and in `curl.exe` | **PASS** for Chrome and `curl.exe`; **FAIL** for the Windows resolver (PowerShell, .NET, Python) — a finding, see below | §3.1 |

### 3.1 Check e — `*.iav.localhost` resolution (host, no Docker needed)

Setup: a throwaway Python server bound to loopback only, serving one page:

```powershell
python -m http.server 8099 --bind 127.0.0.1 --directory <scratch>\echo
```

Commands run and actual results:

```text
PS> curl.exe -sS -m 5 -v http://spike.iav.localhost:8099/
* Host spike.iav.localhost:8099 was resolved.
*   Trying [::1]:8099...
*   Trying 127.0.0.1:8099...
< HTTP/1.0 200 OK
<h1>IAV spike check e: served from 127.0.0.1:8099</h1>

PS> curl.exe -sS -m 5 -o NUL -w "%{remote_ip} %{http_code}" http://k3f9q2-web.iav.localhost:8099/
127.0.0.1 200

Chrome 158 → http://k3f9q2-web.iav.localhost:8099/
  page text: "IAV spike check e: served from 127.0.0.1:8099"   (title "iav spike e")
  server log: 127.0.0.1 - - [26/Nov/2026 17:10:14] "GET / HTTP/1.1" 200 -

PS> Resolve-DnsName spike.iav.localhost
FAILED: spike.iav.localhost : DNS name does not exist
PS> Resolve-DnsName localhost
localhost AAAA ::1 / localhost A 127.0.0.1
PS> [System.Net.Dns]::GetHostAddresses('spike.iav.localhost')
FAILED: No such host is known
PS> Invoke-WebRequest http://spike.iav.localhost:8099/
FAILED: The remote name could not be resolved: 'spike.iav.localhost'
PS> python -c "import socket; socket.getaddrinfo('spike.iav.localhost', 80)"
socket.gaierror: [Errno 11001] getaddrinfo failed
```

Server stopped afterwards. Edge and Firefox weren't tested (Edge is Chromium; Firefox also special-cases
`*.localhost`, unverified here).

**Finding:** browsers and curl special-case `*.localhost` themselves (RFC 6761); the Windows resolver doesn't.
Any host-side tool using the OS resolver — Python scanners, sqlmap, PowerShell, a host-run Kanine — can't use
subdomain URLs. Consequences, carried into the docs:

- The Access tab shows `127.0.0.1:<port>` commands for host tools and keeps subdomain URLs for the browser;
  every service gets a TCP port, HTTP included (architecture §4, decision D0-3).
- External benchmark mode targets `127.0.0.1:<port>` only (benchmark.md §2).
- No hosts-file hacks: hosts files don't support wildcards and need admin rights.

### 3.2 Checks a–d — run 1

Run 2026-11-27 10:09–10:18 on the host, Docker Desktop 4.100.1 / Engine 29.9.3 / Compose v5.7.1, default
variant (edge network with `enable_ip_masquerade=false`):

```powershell
$env:Path = "$env:ProgramFiles\Docker\Docker\resources\bin;$env:Path"   # the shell predates the install
.\spikes\networking\run-spike.ps1
```

Full log: `spikes/networking/results/spike-20261127-100923.log` (+ `.csv`). Before the run I added probes for
Docker Desktop's HTTP proxy and for `host.docker.internal` by IP (ctl-3, a-7, a-8, c-12…c-14, c-i5, c-i6),
because `docker info` showed the engine proxy and a name-based probe from an internal network could pass only
because DNS fails. Positive controls (ctl-1…3, a-0, c-0) show that the probes connect when a path exists.

Images, pulled by tag, digests as recorded (Traefik reported `Version: 3.8.0`):

```text
busybox@sha256:a7dbc319b1438115a207e11930dc4bb3e643dcb3ec0bdd694bb36cd8fad289ec  size=6767335
alpine/socat@sha256:5aa280c6fc5bee94dbd2bbdf2a58d30f50396eaa110be84b03636945b157ae68  size=23580959
traefik@sha256:00c9734983e74ae35a1fc18eaee9e9da13f3dde95c4e45b3b8c3b60e0dbd2d17  size=292481838
tecnativa/docker-socket-proxy@sha256:be1ac64f33bd82043beb504822a17ba6b71668ea1ad7cf51a9a01d27bb7ab047  size=66270359
docker@sha256:4e60c31615e83523afbb59773b25d055c0da9edcd5f80a4c6a6eebad49de1a25  size=224547499
```

Summary as printed by the runner:

```text
Id                     Check                                                                   Expected Got     Verdict
ctl-1                  default bridge -> 1.1.1.1:80 (control)                                  ok       ok      PASS
ctl-2                  default bridge DNS example.com (control)                                ok       ok      PASS
ctl-3                  default bridge -> http.docker.internal (192.168.65.1):3128 (control)    ok       ok      PASS
a-0                    target serves on 8080 inside the container (control)                    ok       ok      PASS
a-1                    host curl 127.0.0.1:18080 (published from internal-only container)      blocked  blocked PASS
a-2                    internal-only container -> 1.1.1.1:80                                   blocked  blocked PASS
a-3                    internal-only container -> 8.8.8.8:53/tcp                               blocked  blocked PASS
a-4                    internal-only container resolves example.com (DNS egress)               blocked  blocked PASS
a-5                    internal-only container -> 8.8.8.8 DNS direct                           blocked  blocked PASS
a-6                    internal-only container resolves host.docker.internal                   blocked  blocked INFO
a-7                    internal-only container -> Desktop HTTP proxy 192.168.65.1:3128         blocked  blocked PASS
a-8                    internal-only container -> host.docker.internal IP 192.168.65.254:18080 blocked  blocked PASS
b-0                    instance a+b up --wait through generated override                       ok       ok      PASS
b-1                    host -> 127.0.0.1:49213 reaches instance a via sidecar                  ok       ok      PASS
b-2                    host -> http://a-web.iav.localhost via Traefik                          ok       ok      PASS
b-3                    host -> http://b-web.iav.localhost via Traefik                          ok       ok      PASS
b-4                    host -> http://iav.localhost (API stub) via Traefik                     ok       ok      PASS
b-6                    a-web -> 1.1.1.1:80 (lab egress)                                        blocked  blocked PASS
b-7                    a-web resolves example.com (DNS egress)                                 blocked  blocked PASS
b-8                    sidecar -> 1.1.1.1:80 (sidecar egress, EDGE_MASQ=false)                 blocked  ok      INFO
c-0                    a-web -> a sidecar (own instance; control)                              ok       ok      PASS
c-1                    a-web -> b-web IP:8080                                                  blocked  blocked PASS
c-2                    a-web -> b sidecar (inst net IP):8080                                   blocked  blocked PASS
c-3                    a-web -> b sidecar (edge IP):8080                                       blocked  blocked PASS
c-4                    a-web -> traefik (edge IP):80                                           blocked  blocked PASS
c-5                    a-web -> traefik (front IP):80                                          blocked  blocked PASS
c-6                    a-web -> api stub IP:8000                                               blocked  blocked PASS
c-dns-traefik          a-web resolves name 'traefik'                                           blocked  blocked PASS
c-dns-api-stub         a-web resolves name 'api-stub'                                          blocked  blocked PASS
c-dns-b.sidecar        a-web resolves name 'b.sidecar'                                         blocked  blocked PASS
c-dns-iavspike-b-web-1 a-web resolves name 'iavspike-b-web-1'                                  blocked  blocked PASS
c-7                    a-web -> own network gateway:80 (Traefik published port)                blocked  blocked PASS
c-8                    a-web -> own network gateway:49214 (instance b published port)          blocked  blocked PASS
c-9                    a-web -> host.docker.internal:80                                        blocked  blocked PASS
c-10                   a-web -> host.docker.internal:49214                                     blocked  blocked PASS
c-11                   a-web -> gateway.docker.internal:80                                     blocked  blocked PASS
c-12                   a-web -> host.docker.internal IP 192.168.65.254:80                      blocked  blocked PASS
c-13                   a-web -> host.docker.internal IP 192.168.65.254:49214                   blocked  blocked PASS
c-14                   a-web -> Desktop HTTP proxy 192.168.65.1:3128                           blocked  blocked PASS
c-i1                   a sidecar -> traefik:80 (edge)                                          ok       ok      INFO
c-i2                   a sidecar -> b.sidecar:8080 (edge)                                      ok       ok      INFO
c-i3                   a sidecar -> api-stub:8000 (front only)                                 blocked  blocked INFO
c-i4                   a sidecar -> traefik with Host: b-web (forged)                          ok       ok      INFO
c-i5                   a sidecar -> Desktop HTTP proxy 192.168.65.1:3128 (EDGE_MASQ=false)     blocked  ok      INFO
c-i6                   a sidecar -> host.docker.internal IP 192.168.65.254:49214               blocked  ok      INFO
d-0                    docker compose available in docker:cli                                  ok       ok      PASS
d-1                    compose config (merged, normalised) via proxy                           ok       ok      PASS
d-2                    compose up -d --wait via proxy                                          ok       ok      PASS
d-3                    instance d reachable on 127.0.0.1:49215                                 ok       ok      PASS
d-4                    docker exec through proxy (EXEC=1)                                      ok       ok      PASS
d-5                    docker build through proxy (BUILD=0)                                    blocked  blocked PASS   <- false pass, see below
d-6                    docker system df through proxy (SYSTEM=0)                               blocked  blocked PASS
d-7                    docker plugin ls through proxy (PLUGINS=0)                              blocked  blocked PASS
d-8                    proxy accepts create --privileged -v /:/host (body not filtered)        ok       ok      INFO
d-9                    compose down -v --remove-orphans via proxy                              ok       ok      PASS
d-min-INFO             compose up+down still works with INFO=0                                 ok       ok      INFO
d-min-VOLUMES          compose up+down still works with VOLUMES=0                              ok       blocked INFO
d-min-EVENTS           compose up+down still works with EVENTS=0                               ok       ok      INFO
d-min-ALLOW_START      compose up+down still works with ALLOW_START=0                          ok       ok      INFO
d-min-ALLOW_STOP       compose up+down still works with ALLOW_STOP=0                           ok       ok      INFO
d-min-ALLOW_RESTARTS   compose up+down still works with ALLOW_RESTARTS=0                       ok       ok      INFO
d-min-IMAGES           compose up+down still works with IMAGES=0                               ok       blocked INFO
d-min-EXEC             compose up+down still works with EXEC=0                                 ok       ok      INFO
```

(The `<- false pass` marker is mine; everything else is the runner's output. b-5 has no verdict, its output is
below.)

Selected raw output (all from the log):

```text
### check a: what did Docker publish?            -> nothing: the port isn't bound at all
> docker port iavspike-check-a-target-1
    [exit 0]
> docker inspect ... iavspike-check-a-target-1
    {"8080/tcp":[]} iavspike-check-a_isolated=172.18.0.2 gw=invalid IP
### a-1
> curl.exe -sS -m 5 http://127.0.0.1:18080/
    curl: (7) Failed to connect to 127.0.0.1:18080 after 0 ms: Could not connect to server
### a-4 (b-7 and every c-dns-* probe look the same)
> docker exec iavspike-check-a-target-1 nslookup example.com
    Server: 127.0.0.11 ... ** server can't find example.com: SERVFAIL
### c-9
> docker exec iavspike-a-web-1 nc -z -w 3 host.docker.internal 80
    nc: bad address 'host.docker.internal'

### core: edge network options                    -> the option WAS applied
    iavspike-edge internal=false opts={"com.docker.network.bridge.enable_ip_masquerade":"false",...} ipam=[{"Subnet":"172.19.0.0/16","Gateway":"172.19.0.1"}]
### b-1 / b-2 / b-4
> curl.exe -sS -m 5 http://127.0.0.1:49213/        ->  instance a
> curl.exe -sS -m 5 http://a-web.iav.localhost/    ->  instance a
> curl.exe -sS -m 5 http://iav.localhost/          ->  iav api stub
### b-5 listeners on the Windows host
    127.0.0.1  49213
    127.0.0.1     80
### b-8 / c-i5 / c-i6                             -> the sidecar has egress and a host route anyway
> docker exec iavspike-a-iav-sidecar-1 nc -z -w 3 1.1.1.1 80             [exit 0]
> docker exec iavspike-a-iav-sidecar-1 nc -z -w 3 192.168.65.1 3128      [exit 0]
> docker exec iavspike-a-iav-sidecar-1 nc -z -w 3 192.168.65.254 49214   [exit 0]
### c-i4
> docker exec iavspike-a-iav-sidecar-1 wget -q -O - --header Host: b-web.iav.localhost http://traefik/
    instance b

### d-6 (d-7 identical)
> docker exec iavspike-check-d-cli-1 docker system df
    Error response from daemon: <html><body><h1>403 Forbidden</h1> Request forbidden by administrative rules.
### d-8
> docker exec iavspike-check-d-cli-1 docker create --name iavspike-priv-demo --privileged -v /:/host busybox:1.37 true
    28848f23e4cd7fa3f6f28acd8c2d66d57a716cc47918a653c0c8359f4b40210f      [exit 0]
### d-5                                           -> NOT refused by the proxy
> docker exec iavspike-check-d-cli-1 sh -c echo FROM busybox:1.37 | docker build -q -
    WARNING: No output specified with docker-container driver. ...
    ERROR: failed to build: failed to solve: failed to fetch anonymous token: Get "https://auth.docker.io/token?...":
    dial tcp: lookup auth.docker.io on 127.0.0.11:53: server misbehaving
### d-min VOLUMES=0: compose up
    Error response from daemon: <html><body><h1>403 Forbidden</h1> ...
### d-min IMAGES=0: compose up
    unable to get image 'busybox:1.37': Error response from daemon: <html><body><h1>403 Forbidden</h1> ...
```

**The d-5 false pass.** After the run, `docker ps -a` still listed a container the runner's `iavspike*`
teardown filter doesn't match:

```text
PS> docker ps -a --format '{{.Names}} {{.Image}} {{.Status}}'
buildx_buildkit_default moby/buildkit:buildx-stable-1 Up 3 minutes
PS> docker inspect -f 'privileged={{.HostConfig.Privileged}} network={{.HostConfig.NetworkMode}} ...' buildx_buildkit_default
privileged=true network=bridge created=2026-11-27T10:12:15.169915749Z binds=null mounts=volume:buildx_buildkit_default_state->/var/lib/buildkit
```

So with `BUILD=0`, the CLI in `docker:cli` pulled `moby/buildkit`, created and started a **privileged**
container on the default bridge (which has egress), and ran the build there — all through CONTAINERS, IMAGES,
VOLUMES and POST. The build failed only because the *CLI* container (on the internal `iavspike-ctl` network)
couldn't resolve `auth.docker.io` for the registry token. I removed the container, its volume and the image
(`docker rm -f`, `docker volume rm`, `docker image rm`), then re-tested the build endpoints on the raw API
(§3.3, part g).

### 3.3 Follow-up spike — v2 edge design, build endpoints, minimal grants

Written after run 1, to test fixes for b-8 and d-5 (both throwaway, like the rest of `spikes/`):

- `core-v2/compose.yaml` + `core-v2/dynamic/routes.yml`: edge network **`internal: true`**; Traefik is the only
  container on a non-internal network (front) and publishes **every** host port — `127.0.0.1:80` and the
  per-instance TCP ports via TCP routers (``HostSNI(`*`)``); its entrypoints bind to its **front IP only**
  (`172.29.250.10`), so nothing on the edge network can connect to Traefik.
- `lab/override-v2.yaml`: the sidecar publishes **no** ports and joins the internal edge network.
- `run-spike-followup.ps1`: part v (v2), part g (build endpoints, buildx), part m (minimal grants).

Run 2026-11-27 10:19, then a Chrome check while v2 was up, then `-TeardownOnly`:

```powershell
.\spikes\networking\run-spike-followup.ps1 -Keep          # log: results/followup-20261127-101912.log (+ .csv)
#   Chrome check -> results/followup-20261127-101912-chrome.log
.\spikes\networking\run-spike-followup.ps1 -TeardownOnly
```

```text
Id   Check                                                                        Expected Got     Verdict
v-0  core2 + instances a, b up --wait (edge internal, no sidecar ports)           ok       ok      PASS
v-1  host -> 127.0.0.1:49213 reaches instance a (TCP via Traefik)                 ok       ok      PASS
v-2  host -> 127.0.0.1:49214 reaches instance b (TCP via Traefik)                 ok       ok      PASS
v-3  host -> http://a-web.iav.localhost via Traefik (HTTP)                        ok       ok      PASS
v-4  host -> http://iav.localhost (API stub) via Traefik                          ok       ok      PASS
v-6  a sidecar -> 1.1.1.1:80 (egress)                                             blocked  blocked PASS
v-7  a sidecar resolves example.com                                               blocked  blocked PASS
v-8  a sidecar -> Desktop HTTP proxy 192.168.65.1:3128                            blocked  blocked PASS
v-9  a sidecar -> host.docker.internal IP 192.168.65.254:49214                    blocked  blocked PASS
v-10 a sidecar -> traefik edge IP 172.29.251.10:80 (entrypoint bound to front IP) blocked  blocked PASS
v-11 a sidecar -> traefik edge IP 172.29.251.10:49214                             blocked  blocked PASS
v-12 a sidecar -> traefik front IP 172.29.250.10:80 (no route)                    blocked  blocked PASS
v-13 a sidecar -> api-stub:8000 (front only)                                      blocked  blocked PASS
v-14 a sidecar -> b.sidecar:8080 (sidecar-to-sidecar on edge; residual)           ok       ok      INFO
v-15 a-web -> 1.1.1.1:80                                                          blocked  blocked PASS
v-16 a-web -> traefik edge IP 172.29.251.10:80                                    blocked  blocked PASS
v-17 a-web -> traefik front IP 172.29.250.10:80                                   blocked  blocked PASS
v-18 a-web -> b sidecar alias b.sidecar:8080                                      blocked  blocked PASS
v-19 a-web -> own sidecar iav-sidecar:8080 (control)                              ok       ok      PASS
g-1  raw POST /build is 403 (BUILD=0)                                             ok       ok      PASS
g-2  raw POST /session is 403 (SESSION=0)                                         ok       ok      PASS
g-3  raw POST /grpc is 403 (GRPC=0)                                               ok       ok      PASS
g-4  raw GET /_ping works (control)                                               ok       ok      PASS
m-1  compose config + up --wait + ps with the 5-grant set                         ok       ok      PASS
m-4  docker exec is denied with EXEC=0 (terminal needs EXEC)                      blocked  blocked PASS
m-5  docker info is denied with INFO=0 (host screen needs INFO)                   blocked  ok      FAIL   <- harness, see below
m-6  docker events is denied with EVENTS=0 (live status needs EVENTS)             blocked  blocked PASS
m-7  container restart with ALLOW_RESTARTS=0                                      blocked  ok      INFO
m-8  compose down with the 5-grant set                                            ok       ok      PASS
```

Selected raw output:

```text
### v: networks
    iavspike-front2 internal=false ipam=[{"Subnet":"172.29.250.0/24","Gateway":"172.29.250.1"}]
    iavspike-edge2 internal=true ipam=[{"Subnet":"172.29.251.0/24","Gateway":"172.29.251.1"}]
### v: published ports (traefik)                  ### v: published ports (a sidecar) - expect none
    80/tcp -> 127.0.0.1:80                            (no output)
    49213/tcp -> 127.0.0.1:49213
    49214/tcp -> 127.0.0.1:49214
### v-5 listeners on the Windows host
    127.0.0.1 49214 / 127.0.0.1 49213 / 127.0.0.1 80
### g-0b buildx builders as seen through the proxy (before any build)
> docker exec iavspike-check-d-cli-1 docker buildx ls
    NAME/NODE     DRIVER/ENDPOINT    STATUS     BUILDKIT   PLATFORMS
    default*      docker-container
     \_ default    \_ default        inactive
### g-0c   docker-buildx, docker-compose plugins; DOCKER_VERSION=29.10.1 DOCKER_BUILDX_VERSION=0.39.1 DOCKER_COMPOSE_VERSION=5.8.0
### g-1 raw POST /build -> 403?  (g-2 /session and g-3 /grpc identical)
      HTTP/1.0 403 Forbidden
    wget: server returned error: HTTP/1.0 403 Forbidden
### m: proxy env as applied (grants only)
    CONTAINERS=1 NETWORKS=1 VOLUMES=1 IMAGES=1 POST=1 PING=1 VERSION=1; INFO=0 EVENTS=0 EXEC=0
    ALLOW_START=0 ALLOW_STOP=0 ALLOW_RESTARTS=0; BUILD COMMIT AUTH DISTRIBUTION PLUGINS SYSTEM SWARM SECRETS
    CONFIGS SERVICES NODES TASKS SESSION GRPC = 0; HAPROXY_VERSION=3.4.7
### m-5 docker info with INFO=0
> docker exec iavspike-check-d-cli-1 docker info --format {{.NCPU}}
    Error response from daemon: <html><body><h1>403 Forbidden</h1> ...
    0
    [exit 0]
### m-7 docker restart with ALLOW_RESTARTS=0 (but CONTAINERS+POST=1)
> docker exec iavspike-check-d-cli-1 docker restart -t 1 iavspike2-m-web-1
    iavspike2-m-web-1      [exit 0]
```

**m-5 is a harness artefact, not a proxy gap:** the proxy returned 403, but `docker info --format` prints
`0` and exits 0 on a server error, so the runner's exit-code verdict is wrong. Counted as a pass on the
evidence; the product's deny tests must check for HTTP 403, not CLI exit codes (d-5 taught the same lesson).

**Chrome 158 on v2** (`results/followup-20261127-101912-chrome.log`): `http://a-web.iav.localhost/` → page text
"instance a"; `http://b-web.iav.localhost/` → "instance b"; `http://127.0.0.1:49213/` → "instance a". Traefik's
access log shows the requests (source `172.29.250.1`, the front network's gateway, for all host traffic):

```text
172.29.250.1 - - [27/Nov/2026:10:20:30 +0000] "GET / HTTP/1.1" 200 11 "-" "-" 5 "a-web@file" "http://a.sidecar:8080" 1ms
172.29.250.1 - - [27/Nov/2026:10:20:40 +0000] "GET / HTTP/1.1" 200 11 "-" "-" 7 "b-web@file" "http://b.sidecar:8080" 2ms
```

Two more requests in that log came from another local process, not from the spike (removed from this record).
Not investigated; it's a live example of the "other local process" actor (security-model §1).

### 3.4 What the spike establishes

1. **Internal networks hold on Docker Desktop 4.100.1.** A container only on `internal: true` networks has no
   egress by IP or DNS (the embedded resolver answers SERVFAIL), can't reach Docker Desktop's HTTP proxy, can't
   reach the host by `host.docker.internal` name or IP, and Docker doesn't bind its published ports at all.
2. **`enable_ip_masquerade=false` does not remove egress on Docker Desktop.** The option was applied (network
   inspect) and the sidecar still reached `1.1.1.1:80`, the Desktop HTTP proxy and the host. Why wasn't
   investigated. Architecture refinement (4) as first written is **disproved**.
3. **v2 works:** with the edge network internal and Traefik publishing every host port from its front
   address, browsers, `curl.exe` and raw TCP all work, sidecars have no egress or host route and can't
   connect to Traefik, and labs are as isolated as before. Remaining path: sidecar ↔ sidecar on the edge
   network (v-14).
4. **Socket proxy, measured:** compose (config, up `--wait`, ps, down `-v`) needs exactly **CONTAINERS,
   NETWORKS, VOLUMES, IMAGES, POST** (+ PING and VERSION, on by default). The API's other features add
   **EXEC** (terminal), **EVENTS** (live status) and **INFO** (Settings → Host). `ALLOW_START/STOP/RESTARTS`
   only *add* access, so they're redundant once CONTAINERS + POST are granted (m-7, d-min).
5. **Path filtering is not a safety boundary:** with those grants anything can create a privileged container
   with a host-root mount (d-8), and the stock `docker:cli` image does so by itself on `docker build` (its
   default buildx builder is `docker-container`, g-0b). So the API image must ship **no buildx plugin**, and
   the body-inspecting policy proxy (security-model T-2.4) is the only real gate against an API bug or
   compromise.
6. **Every published port is bound to `127.0.0.1`** on the Windows host (b-5, v-5).

## 4. Schema check — `schemas/lab.v1.json` against the worked examples

Run 2026-11-27 08:16 on the host (Windows, PowerShell 5.1), approved by Cameron the same day.

| Item | Value |
|---|---|
| Where | Throwaway venv in Claude's session scratch folder (`…\scratchpad\schema-venv`), **not** in the repo; nothing added to the repo's dependencies |
| Installed | `pip install jsonschema PyYAML` from PyPI → **jsonschema 4.26.0**, **PyYAML 6.0.4** (deps: attrs 26.1.0, jsonschema-specifications 2025.9.1, referencing 0.37.0, rpds-py 2026.9.1, typing_extensions 4.16.0); pip 25.0.1; Python 3.12.10 |
| Script | `…\scratchpad\validate_lab_schema.py` (throwaway, reads the repo read-only). Extracts the first ```` ```yaml ```` block after lab-format.md §10 and §11, loads it with `yaml.safe_load`, runs `Draft202012Validator.check_schema` and validates with a `FormatChecker`; then 16 negative controls (mutations of the valid examples that must be rejected) and a parse of every ```` ```yaml ```` block in `docs/*.md` |
| Result | **PASS** (exit 0) — after fixing two YAML bugs in lab-format.md that the first runs found (below) |

The first two runs failed, both times on **YAML syntax in my worked examples**, not on the schema:

```text
run 1: yaml.parser.ParserError: while parsing a flow mapping
         in "<unicode string>", line 31, column 5:
           - { text: What might the login que ...
       expected ',' or '}', but got '?'
       → §10 hint: unquoted "What might the login query look like?" inside { … }. Fixed by quoting.

run 2: B cachecade-redis: INVALID (1 errors)
         at /services/2: Additional properties are not allowed ('password-protected' was unexpected)
       → §11: `description: Metrics cache, password-protected` inside { … } — the comma split it into a
         second key. Fixed by quoting.
```

Final run (command and full output):

```text
PS> & "$s\schema-venv\Scripts\python.exe" -I "$s\validate_lab_schema.py" '%USERPROFILE%\IAV'
jsonschema 4.26.0 / PyYAML 6.0.4 / Python 3.12.10
schema $schema: https://json-schema.org/draft/2020-12/schema
schema $id:     https://github.com/cwsecur1ty/IAV/blob/main/schemas/lab.v1.json
check_schema: OK (schema is a valid Draft 2020-12 schema)

== Worked examples ==
A acme-shop-sqli (sec 10): id='acme-shop-sqli' -> VALID
B cachecade-redis (sec 11): id='cachecade-redis' -> VALID

== Negative controls (each must be INVALID) ==
REJECTED  builtin lab without solver: 'solver' is a required property
REJECTED  builtin lab without variants: 'variants' is a required property
REJECTED  missing expected: 'expected' is a required property
REJECTED  unknown top-level key: Additional properties are not allowed ('privileged' was unexpected)
REJECTED  bad id (uppercase): 'Acme-Shop' does not match '^[a-z0-9]+(-[a-z0-9]+)*$'
REJECTED  bad version (not semver): '1.0' does not match '^(0|[1-9]\\d*)\\.(0|[1-9]\\d*)\\.(0|[1-9]\\d*)(-[0-9A-Za-z.-]+)?$'
REJECTED  OWASP tag without edition: 'A05' does not match '^A(0[1-9]|10):(2021|2025)$'
REJECTED  flag env not IAV_FLAG_*: 'ADMIN_FLAG' does not match '^IAV_FLAG_[A-Z0-9_]+$'
REJECTED  flag inject with env and file: {'service': 'web', 'env': 'IAV_FLAG_ADMIN_PANEL', 'file': '/run/iav/flags/x'} is valid under each of {'require
REJECTED  flag file outside /run/iav/flags: '/etc/flag' does not match '^/run/iav/flags/[a-z0-9-]+$'
REJECTED  expose proxy on tcp service: 'tcp' is not one of ['http', 'https']
REJECTED  solver path with ..: '../../etc/passwd' does not match '^(?!/)(?!.*(^|/)\\.\\.(/|$))[A-Za-z0-9._/-]+$'
REJECTED  proof not flag:/solver:/none: 'trust me' does not match '^(flag:[a-z0-9]+(-[a-z0-9]+)*|solver:[a-z0-9]+(-[a-z0-9]+)*|none)$'
REJECTED  decoy without any match key: {'service': 'web', 'path': '/search', 'note': 'Parameterised decoy: same table, bound parameters'} is not vali
REJECTED  CWE id malformed: '89' does not match '^CWE-[1-9][0-9]*$'
REJECTED  egress as a string: 'yes' is not of type 'boolean'

== Every ```yaml block in docs/*.md parses (PyYAML safe_load) ==
architecture.md: 0 blocks, 0 parse errors
benchmark.md: 0 blocks, 0 parse errors
catalogue.md: 0 blocks, 0 parse errors
environment.md: 0 blocks, 0 parse errors
lab-format.md: 6 blocks, 0 parse errors
roadmap.md: 0 blocks, 0 parse errors
security-model.md: 0 blocks, 0 parse errors
ux.md: 0 blocks, 0 parse errors
spec.md (info only): 1 blocks, 1 parse errors

RESULT: PASS
exit=0
```

(`$s` is the scratch folder. The two `<pinned…>` digest placeholders in lab-format.md's compose blocks are
substituted before parsing; nothing else is.)

**Spec draft (information only in this run):** its draft `lab.yaml` didn't parse —
`mapping values are not allowed here … name: Acme Shop: login bypass` (unquoted `: `). Recorded in
lab-format.md §12; on 2026-11-27 Cameron approved quoting the value in spec.md (decision log), after which the
spec's block parses (re-check below).

```text
PS> & "$s\schema-venv\Scripts\python.exe" -I "$s\validate_lab_schema.py" '%USERPROFILE%\IAV'   # 2026-11-27, after the spec edit (excerpt)
A acme-shop-sqli (sec 10): id='acme-shop-sqli' -> VALID
B cachecade-redis (sec 11): id='cachecade-redis' -> VALID
lab-format.md: 6 blocks, 0 parse errors
spec.md (info only): 1 blocks, 0 parse errors
RESULT: PASS
exit=0
```

**What this does and doesn't show:** the schema is well-formed, accepts both worked examples, and rejects
each of the 16 mutations above. It doesn't show that the examples are *semantically* right (e.g. that every
`proof: flag:x` names a declared flag, or that `inject.service` exists) — those are cross-field linter rules
(lab-format §4, L-M01–05), built and fixture-tested in Phase 1. Agreed by Cameron on 2026-11-27: Phase 1
ports this script into the repo as a pytest that CI runs (roadmap Phase 1).

## 5. Teardown

Check e: the Python server was stopped and the Chrome tab closed. Checks a–d, run 1: the runner removed every
`iavspike*` container and network and verified none were left — but its filter missed the BuildKit builder
that buildx created during d-5 (`buildx_buildkit_default`, volume `buildx_buildkit_default_state`, image
`moby/buildkit:buildx-stable-1`); I removed all three by hand after inspecting them (§3.2). Follow-up: its
teardown also removes any `buildx_buildkit*` container or volume and lists **all** containers, networks and
volumes afterwards — none left except Docker's default `bridge`, `host` and `none` networks (log
`results/followup-*.log`, `-TeardownOnly` run). Pulled images are kept as cache — `busybox:1.37`,
`alpine/socat:latest`, `traefik:v3`, `tecnativa/docker-socket-proxy:latest`, `docker:cli`, about 615 MB
(`docker image rm` them if unwanted). Schema check: the venv and script live only in Claude's session scratch
folder (outside the repo, cleared with the session); nothing was installed into the system Python.

## 6. Addressing and ports (checked 2026-11-27, for Phase 1)

Recorded from PowerShell on the host and against the local engine, after the Phase 0 gate decisions.

**Docker's default address pools.** `docker info` reports `DefaultAddressPools: null` (no `daemon.json`
override), so the engine's built-in pools apply. I created networks without a subnet until the engine
refused, then removed them all (`docker network create --label iav.pooltest=1 iavpooltest-<n>` in a loop):

```text
created without explicit subnet: 29
first error: Error response from daemon: all predefined address pools have been fully subnetted
subnets: 172.18.0.0/16 … 172.31.0.0/16 (14), 192.168.0.0/20, 192.168.16.0/20, 192.168.32.0/20,
         192.168.48.0/20, 192.168.80.0/20 … 192.168.240.0/20 (15; 192.168.64.0/20 skipped — Docker
         Desktop's 192.168.65.0/24 is in it)
explicit subnet while pool exhausted: exit 0   (--internal --subnet 10.213.0.0/24)
remaining test networks: 0
```

So the default pools cap IAV at **29 networks** in total on this machine (the default `bridge` already holds
172.17.0.0/16), and an explicitly addressed network still works when they're exhausted. The first `/20` the
pool hands out, `192.168.0.0/20`, **overlaps this machine's Wi-Fi LAN** (`<wifi-lan-subnet>`, below).

**Host routes** (`Get-NetRoute -AddressFamily IPv4`, multicast/broadcast rows omitted):

| Prefix | Interface |
|---|---|
| `0.0.0.0/0` | Wi-Fi |
| `127.0.0.0/8` | Loopback |
| `<wsl-vethernet-subnet>` | vEthernet (WSL (Hyper-V firewall)) |
| `<wifi-lan-subnet>` | Wi-Fi |

Nothing routes `10.0.0.0/8`, so the Phase 1 defaults `10.212.0.0/16` (control) and `10.213.0.0/16`
(instances) don't overlap anything here (architecture §5.1). No VPN was connected.

**Windows port reservations** (`netsh int ipv4 show excludedportrange protocol=tcp`, `show dynamicport tcp`):

```text
Start Port    End Port
     49869       49968
     50000       50059     *   (* administered)
     50060       50159
     50223       50322
     50323       50422
     50423       50522
     50549       50648
Dynamic Port Range: start 49152, 16384 ports
```

No reservation overlaps 49200–49299 today, but the range sits inside the dynamic range where Hyper-V/WinNAT
reserve these 100-port blocks, and they move between boots (roadmap D1-2).

**WSL networking mode:** NAT (the default; there's no `%USERPROFILE%\.wslconfig`). WSL 2.7.12.0.

## 7. Slice 1B spikes (2026-11-27)

Run through the same path the API uses: the docker CLI and compose plugin **inside `iav-api`**, against the
socket proxy (`DOCKER_HOST=tcp://10.212.2.4:2375`). Compose files: `spikes/phase1b/`.

**1B-a — file flags via Compose `configs.content`** (`configs-content.yaml`; three services that receive the
same content config at `/run/iav/flags/demo`):

```text
ro        (read_only: true)                      cannot create config "spike-cfg_demo" in read-only service ro:
                                                 `file` is the sole supported option
ro_tmpfs  (read_only: true + tmpfs at the dir)   same error
rw        (writable root)                        Started; -r-------- haproxy haproxy 26 /run/iav/flags/demo;
                                                 content correct; /proc/1/environ IAV_FLAG count 0
```

So content configs reach a remote engine (Compose copies the file in through the API), but only into a
container with a writable root. IAV keeps read-only roots, so built-in labs use `inject.env` with
consume-and-scrub; `inject.file` needs `services[].security.readOnly: false` (new linter rule L-M06,
lab-format §5).

**1B-b — link-local metadata subnet** (`link-local.yaml`; an internal network `169.254.169.0/24` with a mock at
`169.254.169.254:80`, a client on it and on a pool `/24`):

```text
instance A: Started; client -> http://169.254.169.254/  -> b'ami-id: spike'
            client -> http://2852039166/ (decimal form)  -> b'ami-id: spike'
            metadata container: ip_unprivileged_port_start=0, uid 10001 (non-root binds :80)
instance B (same subnet, while A runs):
            failed to create network spike-llb_meta: Error response from daemon: invalid pool request:
            Pool overlaps with other one on this address space
```

It works on Docker Desktop, but the engine allows **one** network holding `169.254.169.0/24` at a time, so a
link-local `skyforge-ssrf` could run only one instance per engine. Slice 1B builds the catalogue's fallback
(`metadata.skyforge.internal`); the choice is roadmap D1-8.

**1B-c — sidecar without unprivileged ICMP** (`--sysctl net.ipv4.ping_group_range="1 0"` on the sidecar
image, read-only, `cap_drop ALL`, uid 99):

```text
1	0
ping: permission denied (are you root?)
HAProxy version 3.4.8-1b15b69 2026/11/18 - https://haproxy.org/
```

Then in a real launch (slice 1B API): the sidecar reports `ping_group_range='1\t0'`, `ping` is refused, and the
lab answers through it (§ phase-1b-review.md).

**D1-2 — choosing the TCP range.** `netsh interface ipv4 show excludedportrange protocol=tcp` gave the same
blocks as §6 (all start at 49869 or above; the dynamic range starts at 49152), and `Get-NetTCPConnection
-State Listen` showed one listener between 40000 and 49151, outside 41200–41299. The new default
**41200–41299** is below the dynamic range, clear of every excluded block and of that listener. `iav up` and
`iav doctor` now check this on every start (roadmap 1B).

