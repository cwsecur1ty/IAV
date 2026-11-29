#Requires -Version 5.1
<#
  THROWAWAY SPIKE runner (IAV Phase 0). Not product code.
  Runs networking checks a-d against the local Docker engine, logs every command with its
  real output to results\spike-<timestamp>.log, prints a PASS/FAIL table, then tears down.

  Usage (PowerShell, from the repo root):
    .\spikes\networking\run-spike.ps1                 # default: edge network without masquerade
    .\spikes\networking\run-spike.ps1 -EdgeMasq true  # variant: edge network with masquerade
    .\spikes\networking\run-spike.ps1 -NoTeardown     # leave everything running for manual poking
#>
param(
  [ValidateSet('true', 'false')][string]$EdgeMasq = 'false',
  [switch]$NoTeardown,
  [switch]$SkipMinimalSet
)
$ErrorActionPreference = 'Continue'
$root = $PSScriptRoot
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$resDir = Join-Path $root 'results'
New-Item -ItemType Directory -Force $resDir | Out-Null
$log = Join-Path $resDir "spike-$stamp.log"
$summary = New-Object System.Collections.Generic.List[object]
$env:EDGE_MASQ = $EdgeMasq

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
  # expect: 'ok' (command must succeed) or 'blocked' (command must fail)
  $got = if ($code -eq 0) { 'ok' } else { 'blocked' }
  $verdict = if ($kind -eq 'info') { 'INFO' } elseif ($got -eq $expect) { 'PASS' } else { 'FAIL' }
  $summary.Add([pscustomobject]@{ Id = $id; Check = $desc; Expected = $expect; Got = $got; Verdict = $verdict })
  Log "    => [$verdict] $id : expected $expect, got $got"
}

# TCP connect test from inside a container (busybox/alpine nc). Exit 0 = connected.
function Probe([string]$id, [string]$desc, [string]$ctr, [string]$h, [string]$port, [string]$expect, [string]$kind = 'check') {
  $c = Dk "$id $desc" @('exec', $ctr, 'nc', '-z', '-w', '3', $h, $port)
  Record $id $desc $expect $c $kind
}
function Compose([string]$label, [string]$project, [string[]]$files, [string[]]$rest) {
  $a = @('compose', '-p', $project)
  foreach ($f in $files) { $a += @('-f', (Join-Path $root $f)) }
  return (Dk $label ($a + $rest))
}
function LabUp([string]$inst, [string]$port) {
  $env:INST = $inst; $env:TCP_PORT = $port
  $null = Compose "render merged config for instance $inst" "iavspike-$inst" @('lab\compose.yaml', 'lab\override.yaml') @('config')
  return (Compose "up instance $inst" "iavspike-$inst" @('lab\compose.yaml', 'lab\override.yaml') @('up', '-d', '--wait'))
}
function LabDown([string]$inst, [string]$port) {
  $env:INST = $inst; $env:TCP_PORT = $port
  $null = Compose "down instance $inst" "iavspike-$inst" @('lab\compose.yaml', 'lab\override.yaml') @('down', '-v', '--remove-orphans')
}
# Go-template raw string (backquotes) avoids embedded double quotes, which PowerShell 5.1 mangles for native exes.
function IpOn([string]$ctr, [string]$net) { return (DkOut @('inspect', '-f', ('{{with index .NetworkSettings.Networks `' + $net + '`}}{{.IPAddress}}{{end}}'), $ctr)) }

Log "# IAV networking spike - $stamp - EDGE_MASQ=$EdgeMasq"
Log "# Host: $([Environment]::OSVersion.VersionString); PowerShell $($PSVersionTable.PSVersion)"

# ---------------------------------------------------------------- environment
$null = Dk 'docker version' @('version')
$null = Dk 'docker compose version' @('compose', 'version')
$null = Dk 'docker info (selected)' @('info', '--format', 'ServerVersion={{.ServerVersion}} OS={{.OperatingSystem}} Kernel={{.KernelVersion}} NCPU={{.NCPU}} MemTotal={{.MemTotal}} Cgroup={{.CgroupVersion}} DefaultRuntime={{.DefaultRuntime}} Runtimes={{json .Runtimes}} SecurityOptions={{json .SecurityOptions}} Storage={{.Driver}}')
$null = Invoke-Exe 'curl.exe version' 'curl.exe' @('-V')

# ---------------------------------------------------------------- images (pinned by digest in the log)
$images = @('busybox:1.37', 'alpine/socat:latest', 'traefik:v3', 'tecnativa/docker-socket-proxy:latest', 'docker:cli')
foreach ($img in $images) { $null = Dk "pull $img" @('pull', '-q', $img) }
foreach ($img in $images) { Log ("    digest: " + (DkOut @('image', 'inspect', '--format', '{{index .RepoDigests 0}}  size={{.Size}}', $img))) }
Log ("    traefik version: " + (DkOut @('run', '--rm', 'traefik:v3', 'version')).Replace("`n", ' | '))

# ---------------------------------------------------------------- positive controls
$c = Dk 'control: default-bridge container HAS egress (proves the probe method works)' @('run', '--rm', 'busybox:1.37', 'nc', '-z', '-w', '3', '1.1.1.1', '80')
Record 'ctl-1' 'default bridge -> 1.1.1.1:80 (control)' 'ok' $c
$c = Dk 'control: default-bridge DNS works' @('run', '--rm', 'busybox:1.37', 'nslookup', 'example.com')
Record 'ctl-2' 'default bridge DNS example.com (control)' 'ok' $c

# Docker Desktop special names, resolved from the default bridge, so later probes can use IPs
# (a name-based probe from an internal network could "pass" only because DNS fails).
function ResolveFromBridge([string]$name) {
  $null = Dk "resolve $name from the default bridge" @('run', '--rm', 'busybox:1.37', 'nslookup', $name)
  $txt = DkOut @('run', '--rm', 'busybox:1.37', 'nslookup', $name)
  $m = [regex]::Matches($txt, '(?m)^Address:\s+(\d+\.\d+\.\d+\.\d+)\s*$')
  if ($m.Count -gt 0) { return $m[$m.Count - 1].Groups[1].Value } else { return '' }
}
$hostIp = ResolveFromBridge 'host.docker.internal'
$httpProxyIp = ResolveFromBridge 'http.docker.internal'
Log "    resolved: host.docker.internal=$hostIp http.docker.internal=$httpProxyIp"
if ($httpProxyIp) {
  $c = Dk 'control: default bridge reaches the Docker Desktop HTTP proxy' @('run', '--rm', 'busybox:1.37', 'nc', '-z', '-w', '3', $httpProxyIp, '3128')
  Record 'ctl-3' "default bridge -> http.docker.internal ($httpProxyIp):3128 (control)" 'ok' $c
}

# ---------------------------------------------------------------- check a
$null = Compose 'check a: up' 'iavspike-check-a' @('check-a\compose.yaml') @('up', '-d')
$null = Dk 'check a: what did Docker publish?' @('port', 'iavspike-check-a-target-1')
$null = Dk 'check a: container networks' @('inspect', '-f', '{{json .NetworkSettings.Ports}} {{range $k,$v := .NetworkSettings.Networks}}{{$k}}={{$v.IPAddress}} gw={{$v.Gateway}} {{end}}', 'iavspike-check-a-target-1')
$c = Dk 'check a: control - target serves inside its own netns' @('exec', 'iavspike-check-a-target-1', 'wget', '-q', '-O', '-', 'http://127.0.0.1:8080/')
Record 'a-0' 'target serves on 8080 inside the container (control)' 'ok' $c
$c = Invoke-Exe 'check a: host -> published 127.0.0.1:18080' 'curl.exe' @('-sS', '-m', '5', 'http://127.0.0.1:18080/')
Record 'a-1' 'host curl 127.0.0.1:18080 (published from internal-only container)' 'blocked' $c
Probe 'a-2' 'internal-only container -> 1.1.1.1:80' 'iavspike-check-a-target-1' '1.1.1.1' '80' 'blocked'
Probe 'a-3' 'internal-only container -> 8.8.8.8:53/tcp' 'iavspike-check-a-target-1' '8.8.8.8' '53' 'blocked'
$c = Dk 'a-4 DNS via embedded resolver' @('exec', 'iavspike-check-a-target-1', 'nslookup', 'example.com')
Record 'a-4' 'internal-only container resolves example.com (DNS egress)' 'blocked' $c
$c = Dk 'a-5 DNS direct to 8.8.8.8' @('exec', 'iavspike-check-a-target-1', 'nslookup', 'example.com', '8.8.8.8')
Record 'a-5' 'internal-only container -> 8.8.8.8 DNS direct' 'blocked' $c
$c = Dk 'a-6 host.docker.internal resolves?' @('exec', 'iavspike-check-a-target-1', 'nslookup', 'host.docker.internal')
Record 'a-6' 'internal-only container resolves host.docker.internal' 'blocked' $c 'info'
if ($httpProxyIp) { Probe 'a-7' "internal-only container -> Desktop HTTP proxy ${httpProxyIp}:3128" 'iavspike-check-a-target-1' $httpProxyIp '3128' 'blocked' }
if ($hostIp) { Probe 'a-8' "internal-only container -> host.docker.internal IP ${hostIp}:18080" 'iavspike-check-a-target-1' $hostIp '18080' 'blocked' }
$null = Compose 'check a: down' 'iavspike-check-a' @('check-a\compose.yaml') @('down', '-v', '--remove-orphans')

# ---------------------------------------------------------------- check b (sidecar pattern)
$null = Compose 'core: up (traefik + api stub)' 'iavspike-core' @('core\compose.yaml') @('up', '-d', '--wait')
$null = Dk 'core: edge network options' @('network', 'inspect', '-f', '{{.Name}} internal={{.Internal}} opts={{json .Options}} ipam={{json .IPAM.Config}}', 'iavspike-edge')
$upA = LabUp 'a' '49213'
$upB = LabUp 'b' '49214'
Record 'b-0' 'instance a+b up --wait through generated override' 'ok' ([int]($upA -ne 0 -or $upB -ne 0))
$null = Dk 'instance a network' @('network', 'inspect', '-f', '{{.Name}} internal={{.Internal}} ipam={{json .IPAM.Config}}', 'iavspike-a_default')
$null = Dk 'labels on a-web' @('inspect', '-f', '{{json .Config.Labels}}', 'iavspike-a-web-1')

$c = Invoke-Exe 'b-1 host -> 127.0.0.1:49213 (TCP via sidecar)' 'curl.exe' @('-sS', '-m', '5', 'http://127.0.0.1:49213/')
Record 'b-1' 'host -> 127.0.0.1:49213 reaches instance a via sidecar' 'ok' $c
$c = Invoke-Exe 'b-2 host -> http://a-web.iav.localhost/ (Traefik -> sidecar)' 'curl.exe' @('-sS', '-m', '5', 'http://a-web.iav.localhost/')
Record 'b-2' 'host -> http://a-web.iav.localhost via Traefik' 'ok' $c
$c = Invoke-Exe 'b-3 host -> http://b-web.iav.localhost/' 'curl.exe' @('-sS', '-m', '5', 'http://b-web.iav.localhost/')
Record 'b-3' 'host -> http://b-web.iav.localhost via Traefik' 'ok' $c
$c = Invoke-Exe 'b-4 host -> http://iav.localhost/ (API stub)' 'curl.exe' @('-sS', '-m', '5', 'http://iav.localhost/')
Record 'b-4' 'host -> http://iav.localhost (API stub) via Traefik' 'ok' $c
$c = Invoke-Exe 'b-5 the TCP port is loopback-only (bound address check)' 'powershell.exe' @('-NoProfile', '-Command', "Get-NetTCPConnection -State Listen -LocalPort 49213,80 | Select-Object LocalAddress,LocalPort | Format-Table -AutoSize | Out-String")
Probe 'b-6' 'a-web -> 1.1.1.1:80 (lab egress)' 'iavspike-a-web-1' '1.1.1.1' '80' 'blocked'
$c = Dk 'b-7 a-web DNS egress' @('exec', 'iavspike-a-web-1', 'nslookup', 'example.com')
Record 'b-7' 'a-web resolves example.com (DNS egress)' 'blocked' $c
Probe 'b-8' "sidecar -> 1.1.1.1:80 (sidecar egress, EDGE_MASQ=$EdgeMasq)" 'iavspike-a-iav-sidecar-1' '1.1.1.1' '80' $(if ($EdgeMasq -eq 'false') { 'blocked' } else { 'ok' }) 'info'

# ---------------------------------------------------------------- check c (cross-instance / control plane)
$bWebIp = IpOn 'iavspike-b-web-1' 'iavspike-b_default'
$bSideInstIp = IpOn 'iavspike-b-iav-sidecar-1' 'iavspike-b_default'
$bSideEdgeIp = IpOn 'iavspike-b-iav-sidecar-1' 'iavspike-edge'
$trEdgeIp = IpOn 'iavspike-core-traefik-1' 'iavspike-edge'
$trFrontIp = IpOn 'iavspike-core-traefik-1' 'iavspike-front'
$apiIp = IpOn 'iavspike-core-api-stub-1' 'iavspike-front'
$aGw = DkOut @('network', 'inspect', '-f', '{{range .IPAM.Config}}{{.Gateway}}{{end}}', 'iavspike-a_default')
Log "    ips: b-web=$bWebIp b-sidecar(inst)=$bSideInstIp b-sidecar(edge)=$bSideEdgeIp traefik(edge)=$trEdgeIp traefik(front)=$trFrontIp api=$apiIp a-gateway=$aGw"
$A = 'iavspike-a-web-1'
Probe 'c-0' 'a-web -> a sidecar (own instance; control)' $A 'iav-sidecar' '8080' 'ok'
Probe 'c-1' 'a-web -> b-web IP:8080' $A $bWebIp '8080' 'blocked'
Probe 'c-2' 'a-web -> b sidecar (inst net IP):8080' $A $bSideInstIp '8080' 'blocked'
Probe 'c-3' 'a-web -> b sidecar (edge IP):8080' $A $bSideEdgeIp '8080' 'blocked'
Probe 'c-4' 'a-web -> traefik (edge IP):80' $A $trEdgeIp '80' 'blocked'
Probe 'c-5' 'a-web -> traefik (front IP):80' $A $trFrontIp '80' 'blocked'
Probe 'c-6' 'a-web -> api stub IP:8000' $A $apiIp '8000' 'blocked'
foreach ($n in @('traefik', 'api-stub', 'b.sidecar', 'iavspike-b-web-1')) {
  $c = Dk "c-dns a-web resolves '$n'?" @('exec', $A, 'nslookup', $n)
  Record "c-dns-$n" "a-web resolves name '$n'" 'blocked' $c
}
if ($aGw) {
  Probe 'c-7' 'a-web -> own network gateway:80 (Traefik published port)' $A $aGw '80' 'blocked'
  Probe 'c-8' 'a-web -> own network gateway:49214 (instance b published port)' $A $aGw '49214' 'blocked'
}
Probe 'c-9' 'a-web -> host.docker.internal:80' $A 'host.docker.internal' '80' 'blocked'
Probe 'c-10' 'a-web -> host.docker.internal:49214' $A 'host.docker.internal' '49214' 'blocked'
Probe 'c-11' 'a-web -> gateway.docker.internal:80' $A 'gateway.docker.internal' '80' 'blocked'
if ($hostIp) {
  Probe 'c-12' "a-web -> host.docker.internal IP ${hostIp}:80" $A $hostIp '80' 'blocked'
  Probe 'c-13' "a-web -> host.docker.internal IP ${hostIp}:49214" $A $hostIp '49214' 'blocked'
}
if ($httpProxyIp) { Probe 'c-14' "a-web -> Desktop HTTP proxy ${httpProxyIp}:3128" $A $httpProxyIp '3128' 'blocked' }
# Informational: what a compromised SIDECAR could reach (residual risk, see security-model.md)
$S = 'iavspike-a-iav-sidecar-1'
Probe 'c-i1' 'a sidecar -> traefik:80 (edge)' $S 'traefik' '80' 'ok' 'info'
Probe 'c-i2' 'a sidecar -> b.sidecar:8080 (edge)' $S 'b.sidecar' '8080' 'ok' 'info'
Probe 'c-i3' 'a sidecar -> api-stub:8000 (front only)' $S 'api-stub' '8000' 'blocked' 'info'
$c = Dk 'c-i4 a sidecar -> Traefik with forged Host: b-web.iav.localhost' @('exec', $S, 'wget', '-q', '-O', '-', '--header', 'Host: b-web.iav.localhost', 'http://traefik/')
Record 'c-i4' 'a sidecar -> traefik with Host: b-web (forged)' 'ok' $c 'info'
if ($httpProxyIp) { Probe 'c-i5' "a sidecar -> Desktop HTTP proxy ${httpProxyIp}:3128 (EDGE_MASQ=$EdgeMasq)" $S $httpProxyIp '3128' 'blocked' 'info' }
if ($hostIp) { Probe 'c-i6' "a sidecar -> host.docker.internal IP ${hostIp}:49214" $S $hostIp '49214' 'blocked' 'info' }

# ---------------------------------------------------------------- check d (compose CLI via socket proxy)
$null = Compose 'check d: up socket proxy + cli' 'iavspike-check-d' @('check-d\compose.yaml') @('up', '-d')
$CLI = 'iavspike-check-d-cli-1'
$c = Dk 'd-0 compose plugin present in docker:cli' @('exec', $CLI, 'docker', 'compose', 'version')
Record 'd-0' 'docker compose available in docker:cli' 'ok' $c
$c = Dk 'd-1 compose config via proxy' @('exec', '-e', 'INST=d', '-e', 'TCP_PORT=49215', $CLI, 'docker', 'compose', '-p', 'iavspike-d', '-f', '/lab/compose.yaml', '-f', '/lab/override.yaml', 'config', '--quiet')
Record 'd-1' 'compose config (merged, normalised) via proxy' 'ok' $c
$c = Dk 'd-2 compose up --wait via proxy' @('exec', '-e', 'INST=d', '-e', 'TCP_PORT=49215', $CLI, 'docker', 'compose', '-p', 'iavspike-d', '-f', '/lab/compose.yaml', '-f', '/lab/override.yaml', 'up', '-d', '--wait')
Record 'd-2' 'compose up -d --wait via proxy' 'ok' $c
$c = Invoke-Exe 'd-3 host -> 127.0.0.1:49215 (instance created through the proxy)' 'curl.exe' @('-sS', '-m', '5', 'http://127.0.0.1:49215/')
Record 'd-3' 'instance d reachable on 127.0.0.1:49215' 'ok' $c
$c = Dk 'd-4 exec via proxy (terminal path)' @('exec', $CLI, 'docker', 'exec', 'iavspike-d-web-1', 'cat', '/www/index.html')
Record 'd-4' 'docker exec through proxy (EXEC=1)' 'ok' $c
$c = Dk 'd-5 build is denied' @('exec', $CLI, 'sh', '-c', 'echo FROM busybox:1.37 | docker build -q -')
Record 'd-5' 'docker build through proxy (BUILD=0)' 'blocked' $c
$c = Dk 'd-6 system df is denied' @('exec', $CLI, 'docker', 'system', 'df')
Record 'd-6' 'docker system df through proxy (SYSTEM=0)' 'blocked' $c
$c = Dk 'd-7 plugin ls is denied' @('exec', $CLI, 'docker', 'plugin', 'ls')
Record 'd-7' 'docker plugin ls through proxy (PLUGINS=0)' 'blocked' $c
$c = Dk 'd-8 a privileged container with a host-root mount can still be CREATED (not started)' @('exec', $CLI, 'docker', 'create', '--name', 'iavspike-priv-demo', '--privileged', '-v', '/:/host', 'busybox:1.37', 'true')
Record 'd-8' 'proxy accepts create --privileged -v /:/host (body not filtered)' 'ok' $c 'info'
$null = Dk 'd-8 cleanup' @('rm', '-f', 'iavspike-priv-demo')
$c = Dk 'd-9 compose down via proxy' @('exec', '-e', 'INST=d', '-e', 'TCP_PORT=49215', $CLI, 'docker', 'compose', '-p', 'iavspike-d', '-f', '/lab/compose.yaml', '-f', '/lab/override.yaml', 'down', '-v', '--remove-orphans')
Record 'd-9' 'compose down -v --remove-orphans via proxy' 'ok' $c
$null = Dk 'd: socket-proxy denials (403) seen so far' @('logs', 'iavspike-check-d-socket-proxy-1')

if (-not $SkipMinimalSet) {
  # Drop one grant at a time and re-run up/down, to find which grants compose actually needs.
  foreach ($g in @('INFO', 'VOLUMES', 'EVENTS', 'ALLOW_START', 'ALLOW_STOP', 'ALLOW_RESTARTS', 'IMAGES', 'EXEC')) {
    Set-Item -Path "env:G_$g" -Value '0'
    $null = Compose "d-min: recreate proxy with $g=0" 'iavspike-check-d' @('check-d\compose.yaml') @('up', '-d', '--force-recreate', 'socket-proxy')
    $up = Dk "d-min $g=0: compose up" @('exec', '-e', 'INST=d', '-e', 'TCP_PORT=49215', $CLI, 'docker', 'compose', '-p', 'iavspike-d', '-f', '/lab/compose.yaml', '-f', '/lab/override.yaml', 'up', '-d', '--wait')
    $down = Dk "d-min $g=0: compose down" @('exec', '-e', 'INST=d', '-e', 'TCP_PORT=49215', $CLI, 'docker', 'compose', '-p', 'iavspike-d', '-f', '/lab/compose.yaml', '-f', '/lab/override.yaml', 'down', '-v', '--remove-orphans')
    Record "d-min-$g" "compose up+down still works with $g=0" 'ok' ([int]($up -ne 0 -or $down -ne 0)) 'info'
    if ($up -ne 0 -or $down -ne 0) {
      # make sure nothing is left behind using the real socket
      $env:INST = 'd'; $env:TCP_PORT = '49215'
      $null = Compose "d-min cleanup after $g" 'iavspike-d' @('lab\compose.yaml', 'lab\override.yaml') @('down', '-v', '--remove-orphans')
    }
    Remove-Item -Path "env:G_$g"
  }
}

# ---------------------------------------------------------------- teardown
if (-not $NoTeardown) {
  $null = Compose 'teardown check d' 'iavspike-check-d' @('check-d\compose.yaml') @('down', '-v', '--remove-orphans')
  LabDown 'a' '49213'
  LabDown 'b' '49214'
  LabDown 'd' '49215'
  $null = Compose 'teardown core' 'iavspike-core' @('core\compose.yaml') @('down', '-v', '--remove-orphans')
  # d-5 makes buildx create a privileged BuildKit builder through the proxy; it isn't named iavspike*
  foreach ($n in (DkOut @('ps', '-a', '--filter', 'name=buildx_buildkit', '--format', '{{.Names}}')).Split("`n")) { if ($n) { $null = Dk "remove $n" @('rm', '-f', $n) } }
  foreach ($v in (DkOut @('volume', 'ls', '-q', '--filter', 'name=buildx_buildkit')).Split("`n")) { if ($v) { $null = Dk "remove volume $v" @('volume', 'rm', $v) } }
  $null = Dk 'verify: no iavspike containers left' @('ps', '-a', '--filter', 'name=iavspike', '--format', '{{.Names}} {{.Status}}')
  $null = Dk 'verify: no buildx builders left' @('ps', '-a', '--filter', 'name=buildx_buildkit', '--format', '{{.Names}}')
  $null = Dk 'verify: no iavspike networks left' @('network', 'ls', '--filter', 'name=iavspike', '--format', '{{.Name}}')
}

Log ''
Log '## Summary'
$table = $summary | Format-Table -AutoSize | Out-String -Width 220
Log $table
$summary | Export-Csv -NoTypeInformation -Encoding UTF8 -Path (Join-Path $resDir "spike-$stamp.csv")
Log "Log: $log"
