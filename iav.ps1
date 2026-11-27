# IAV host CLI wrapper for Windows PowerShell. Usage: .\iav.ps1 <command> [args]
# Runs tools\iav (stdlib-only Python). Commands: up, down, status, setup-code, labs build, logs.
# No $ErrorActionPreference = "Stop" here: docker writes progress to stderr, which PowerShell 5.1 would
# otherwise turn into a terminating error. The exit code is passed through instead.
$python = Get-Command python -ErrorAction SilentlyContinue
if ($python) { $exe = $python.Source; $pre = @() }
else {
  $py = Get-Command py -ErrorAction SilentlyContinue
  if (-not $py) { Write-Host "Python 3.10+ is required (python or py on PATH)."; exit 1 }
  $exe = $py.Source; $pre = @("-3")
}
& $exe @pre (Join-Path $PSScriptRoot "tools\iav") @args
exit $LASTEXITCODE
