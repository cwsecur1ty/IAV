#Requires -Version 5.1
<#
  THROWAWAY SPIKE follow-up (IAV Phase 0). Not product code.
  Written after the first run (results\spike-20261127-100923.log) found:
    - b-8 / c-i5 / c-i6: an edge network with masquerade off still has egress on Docker Desktop;
    - d-5: "BUILD=0" did not stop the CLI from building - buildx created a privileged BuildKit container
      through CONTAINERS+IMAGES+VOLUMES+POST, and the build only failed on DNS.
  Part v: variant v2 (edge network internal; Traefik publishes all host ports, entrypoints on its front IP).
  Part g: raw-API checks of the build endpoints, and why buildx used a docker-container builder.
  Part m: the combined minimal grant set for compose, and what the API's other features need.

  Usage (PowerShell, from the repo root):
    .\spikes\networking\run-spike-followup.ps1               # run everything, tear down
    .\spikes\networking\run-spike-followup.ps1 -Keep         # leave core2 + instances a/b running (browser check)
    .\spikes\networking\run-spike-followup.ps1 -TeardownOnly # remove everything this script creates
#>
param([switch]$Keep, [switch]$TeardownOnly)
$ErrorActionPreference = 'Continue'
$root = $PSScriptRoot
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$resDir = Join-Path $root 'results'
New-Item -ItemType Directory -Force $resDir | Out-Null
$log = Join-Path $resDir "followup-$stamp.log"
$summary = New-Object System.Collections.Generic.List[object]

function Log([string]$s) { Write-Host $s; Add-Content -Path $log -Value $s -Encoding utf8 }
function Invoke-Exe([string]$label, [string]$exe, [string[]]$a) {
  Log ''
  Log "### $label"
  Log ("> $exe " + ($a -join ' '))
  $out = & $exe @a 2>&1 | ForEach-Object { "$_" }
  $code = $LASTEXITCODE
  foreach ($l in $out) { Log "    $l" }
  Log "    [exit $code]"
  return $code
}
function Dk([string]$label, [string[]]$a) { return (Invoke-Exe $label 'docker' $a) }
function DkOut([string[]]$a) { return ((& docker @a 2>$null) -join "`n").Trim() }
function Record([string]$id, [string]$desc, [string]$expect, [int]$code, [string]$kind = 'check') {
  $got = if ($code -eq 0) { 'ok' } else { 'blocked' }
  $verdict = if ($kind -eq 'info') { 'INFO' } elseif ($got -eq $expect) { 'PASS' } else { 'FAIL' }
  $summary.Add([pscustomobject]@{ Id = $id; Check = $desc; Expected = $expect; Got = $got; Verdict = $verdict })
  Log "    => [$verdict] $id : expected $expect, got $got"
}
function Probe([string]$id, [string]$desc, [string]$ctr, [string]$h, [string]$port, [string]$expect, [string]$kind = 'check') {
  $c = Dk "$id $desc" @('exec', $ctr, 'nc', '-z', '-w', '3', $h, $port)
  Record $id $desc $expect $c $kind
}
function Compose([string]$label, [string]$project, [string[]]$files, [string[]]$rest) {
  $a = @('compose', '-p', $project)
  foreach ($f in $files) { $a += @('-f', (Join-Path $root $f)) }
  return (Dk $label ($a + $rest))
}
function Lab2([string]$inst, [string[]]$rest) {
  $env:INST = $inst
  return (Compose "instance $inst (v2): $($rest -join ' ')" "iavspike2-$inst" @('lab\compose.yaml', 'lab\override-v2.yaml') $rest)
}
function CliCompose([string]$label, [string]$inst, [string[]]$rest) {
  return (Dk $label (@('exec', '-e', "INST=$inst", 'iavspike-check-d-cli-1', 'docker', 'compose', '-p', "iavspike2-$inst", '-f', '/lab/compose.yaml', '-f', '/lab/override-v2.yaml') + $rest))
}
function Teardown {
  $null = Compose 'teardown check d' 'iavspike-check-d' @('check-d\compose.yaml') @('down', '-v', '--remove-orphans')
  foreach ($i in @('a', 'b', 'm')) { $null = Lab2 $i @('down', '-v', '--remove-orphans') }
  $null = Compose 'teardown core2' 'iavspike-core2' @('core-v2\compose.yaml') @('down', '-v', '--remove-orphans')
  # BuildKit builders created through the proxy by buildx (see part g) are not named iavspike*
  foreach ($n in (DkOut @('ps', '-a', '--filter', 'name=buildx_buildkit', '--format', '{{.Names}}')).Split("`n")) { if ($n) { $null = Dk "remove $n" @('rm', '-f', $n) } }
  foreach ($v in (DkOut @('volume', 'ls', '-q', '--filter', 'name=buildx_buildkit')).Split("`n")) { if ($v) { $null = Dk "remove volume $v" @('volume', 'rm', $v) } }
  $null = Dk 'verify: containers left (all)' @('ps', '-a', '--format', '{{.Names}} {{.Status}}')
  $null = Dk 'verify: networks left (all)' @('network', 'ls', '--format', '{{.Name}}')
  $null = Dk 'verify: volumes left (all)' @('volume', 'ls', '-q')
}

Log "# IAV networking spike follow-up - $stamp"
if ($TeardownOnly) { Teardown; Log "Log: $log"; return }

$null = Dk 'docker version (short)' @('version', '--format', 'client={{.Client.Version}} server={{.Server.Version}}')

# ================================================================ part v: variant v2
$null = Compose 'v: core2 up' 'iavspike-core2' @('core-v2\compose.yaml') @('up', '-d', '--wait')
$null = Dk 'v: networks' @('network', 'inspect', '-f', '{{.Name}} internal={{.Internal}} ipam={{json .IPAM.Config}}', 'iavspike-front2', 'iavspike-edge2')
$upA = Lab2 'a' @('up', '-d', '--wait')
$upB = Lab2 'b' @('up', '-d', '--wait')
Record 'v-0' 'core2 + instances a, b up --wait (edge internal, no sidecar ports)' 'ok' ([int]($upA -ne 0 -or $upB -ne 0))
$null = Dk 'v: published ports (traefik)' @('port', 'iavspike-core2-traefik-1')
$null = Dk 'v: published ports (a sidecar) - expect none' @('port', 'iavspike2-a-iav-sidecar-1')

$c = Invoke-Exe 'v-1 host -> 127.0.0.1:49213 (Traefik TCP router -> a sidecar)' 'curl.exe' @('-sS', '-m', '5', 'http://127.0.0.1:49213/')
Record 'v-1' 'host -> 127.0.0.1:49213 reaches instance a (TCP via Traefik)' 'ok' $c
$c = Invoke-Exe 'v-2 host -> 127.0.0.1:49214' 'curl.exe' @('-sS', '-m', '5', 'http://127.0.0.1:49214/')
Record 'v-2' 'host -> 127.0.0.1:49214 reaches instance b (TCP via Traefik)' 'ok' $c
$c = Invoke-Exe 'v-3 host -> http://a-web.iav.localhost/' 'curl.exe' @('-sS', '-m', '5', 'http://a-web.iav.localhost/')
Record 'v-3' 'host -> http://a-web.iav.localhost via Traefik (HTTP)' 'ok' $c
$c = Invoke-Exe 'v-4 host -> http://iav.localhost/ (API stub)' 'curl.exe' @('-sS', '-m', '5', 'http://iav.localhost/')
Record 'v-4' 'host -> http://iav.localhost (API stub) via Traefik' 'ok' $c
$null = Invoke-Exe 'v-5 listeners on the Windows host (expect 127.0.0.1 only)' 'powershell.exe' @('-NoProfile', '-Command', 'Get-NetTCPConnection -State Listen -LocalPort 80,49213,49214 | Select-Object LocalAddress,LocalPort | Format-Table -AutoSize | Out-String')

$S = 'iavspike2-a-iav-sidecar-1'
Probe 'v-6' 'a sidecar -> 1.1.1.1:80 (egress)' $S '1.1.1.1' '80' 'blocked'
$c = Dk 'v-7 a sidecar DNS egress' @('exec', $S, 'nslookup', 'example.com')
Record 'v-7' 'a sidecar resolves example.com' 'blocked' $c
Probe 'v-8' 'a sidecar -> Desktop HTTP proxy 192.168.65.1:3128' $S '192.168.65.1' '3128' 'blocked'
Probe 'v-9' 'a sidecar -> host.docker.internal IP 192.168.65.254:49214' $S '192.168.65.254' '49214' 'blocked'
Probe 'v-10' 'a sidecar -> traefik edge IP 172.29.251.10:80 (entrypoint bound to front IP)' $S '172.29.251.10' '80' 'blocked'
Probe 'v-11' 'a sidecar -> traefik edge IP 172.29.251.10:49214' $S '172.29.251.10' '49214' 'blocked'
Probe 'v-12' 'a sidecar -> traefik front IP 172.29.250.10:80 (no route)' $S '172.29.250.10' '80' 'blocked'
Probe 'v-13' 'a sidecar -> api-stub:8000 (front only)' $S 'api-stub' '8000' 'blocked'
Probe 'v-14' 'a sidecar -> b.sidecar:8080 (sidecar-to-sidecar on edge; residual)' $S 'b.sidecar' '8080' 'ok' 'info'
$A = 'iavspike2-a-web-1'
Probe 'v-15' 'a-web -> 1.1.1.1:80' $A '1.1.1.1' '80' 'blocked'
Probe 'v-16' 'a-web -> traefik edge IP 172.29.251.10:80' $A '172.29.251.10' '80' 'blocked'
Probe 'v-17' 'a-web -> traefik front IP 172.29.250.10:80' $A '172.29.250.10' '80' 'blocked'
Probe 'v-18' 'a-web -> b sidecar alias b.sidecar:8080' $A 'b.sidecar' '8080' 'blocked'
Probe 'v-19' 'a-web -> own sidecar iav-sidecar:8080 (control)' $A 'iav-sidecar' '8080' 'ok'

# ================================================================ part g: build endpoints and buildx
$null = Compose 'g: up socket proxy + cli (default grants)' 'iavspike-check-d' @('check-d\compose.yaml') @('up', '-d', '--force-recreate')
$CLI = 'iavspike-check-d-cli-1'
$null = Dk 'g-0a buildx version in docker:cli' @('exec', $CLI, 'docker', 'buildx', 'version')
$null = Dk 'g-0b buildx builders as seen through the proxy (before any build)' @('exec', $CLI, 'docker', 'buildx', 'ls')
$null = Dk 'g-0c cli plugins shipped in docker:cli' @('exec', $CLI, 'sh', '-c', 'ls /usr/local/libexec/docker/cli-plugins/ 2>/dev/null; env | grep -i -e buildx -e docker_ || true')
$c = Dk 'g-1 raw POST /build -> 403?' @('exec', $CLI, 'sh', '-c', "wget -S -O /dev/null --post-data '' http://socket-proxy:2375/build 2>&1 | tee /dev/stderr | grep -q 403")
Record 'g-1' 'raw POST /build is 403 (BUILD=0)' 'ok' $c
$c = Dk 'g-2 raw POST /session -> 403?' @('exec', $CLI, 'sh', '-c', "wget -S -O /dev/null --post-data '' http://socket-proxy:2375/session 2>&1 | tee /dev/stderr | grep -q 403")
Record 'g-2' 'raw POST /session is 403 (SESSION=0)' 'ok' $c
$c = Dk 'g-3 raw POST /grpc -> 403?' @('exec', $CLI, 'sh', '-c', "wget -S -O /dev/null --post-data '' http://socket-proxy:2375/grpc 2>&1 | tee /dev/stderr | grep -q 403")
Record 'g-3' 'raw POST /grpc is 403 (GRPC=0)' 'ok' $c
$c = Dk 'g-4 raw GET /_ping (control)' @('exec', $CLI, 'wget', '-q', '-O', '-', 'http://socket-proxy:2375/_ping')
Record 'g-4' 'raw GET /_ping works (control)' 'ok' $c
$null = Dk 'g-5 builders through the proxy after the probes' @('exec', $CLI, 'docker', 'buildx', 'ls')

# ================================================================ part m: minimal grants
foreach ($g in @('INFO', 'EVENTS', 'EXEC', 'ALLOW_START', 'ALLOW_STOP', 'ALLOW_RESTARTS')) { Set-Item -Path "env:G_$g" -Value '0' }
$null = Compose 'm: recreate proxy with only CONTAINERS NETWORKS VOLUMES IMAGES POST (+PING VERSION)' 'iavspike-check-d' @('check-d\compose.yaml') @('up', '-d', '--force-recreate', 'socket-proxy')
$null = Dk 'm: proxy env as applied' @('inspect', '-f', '{{range .Config.Env}}{{println .}}{{end}}', 'iavspike-check-d-socket-proxy-1')
$c1 = CliCompose 'm-1 compose config' 'm' @('config', '--quiet')
$c2 = CliCompose 'm-2 compose up -d --wait' 'm' @('up', '-d', '--wait')
$c3 = CliCompose 'm-3 compose ps' 'm' @('ps')
Record 'm-1' 'compose config + up --wait + ps with the 5-grant set' 'ok' ([int]($c1 -ne 0 -or $c2 -ne 0 -or $c3 -ne 0))
$c = Dk 'm-4 docker exec with EXEC=0' @('exec', $CLI, 'docker', 'exec', 'iavspike2-m-web-1', 'true')
Record 'm-4' 'docker exec is denied with EXEC=0 (terminal needs EXEC)' 'blocked' $c
$c = Dk 'm-5 docker info with INFO=0' @('exec', $CLI, 'docker', 'info', '--format', '{{.NCPU}}')
Record 'm-5' 'docker info is denied with INFO=0 (host screen needs INFO)' 'blocked' $c
$c = Dk 'm-6 docker events with EVENTS=0' @('exec', $CLI, 'docker', 'events', '--since', '2m', '--until', '1m')
Record 'm-6' 'docker events is denied with EVENTS=0 (live status needs EVENTS)' 'blocked' $c
$c = Dk 'm-7 docker restart with ALLOW_RESTARTS=0 (but CONTAINERS+POST=1)' @('exec', $CLI, 'docker', 'restart', '-t', '1', 'iavspike2-m-web-1')
Record 'm-7' 'container restart with ALLOW_RESTARTS=0' 'blocked' $c 'info'
$c = CliCompose 'm-8 compose down -v --remove-orphans' 'm' @('down', '-v', '--remove-orphans')
Record 'm-8' 'compose down with the 5-grant set' 'ok' $c
foreach ($g in @('INFO', 'EVENTS', 'EXEC', 'ALLOW_START', 'ALLOW_STOP', 'ALLOW_RESTARTS')) { Remove-Item -Path "env:G_$g" }

# ================================================================ teardown
if ($Keep) {
  $null = Compose 'keep: remove check d only' 'iavspike-check-d' @('check-d\compose.yaml') @('down', '-v', '--remove-orphans')
  Log 'KEEP: core2 and instances a, b are still running. Run with -TeardownOnly afterwards.'
} else { Teardown }

Log ''
Log '## Summary'
Log ($summary | Format-Table -AutoSize | Out-String -Width 220)
$summary | Export-Csv -NoTypeInformation -Encoding UTF8 -Path (Join-Path $resDir "followup-$stamp.csv")
Log "Log: $log"
