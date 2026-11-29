param([ValidateSet('trial','main')][string]$Target='main')
$ErrorActionPreference='Stop'
$reuseRoot=(Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$pointer=Join-Path $reuseRoot ("infra\.runtime\individual-alerts-release\current-"+$Target+".json")
if (-not (Test-Path -LiteralPath $pointer)) { throw 'This target has no activated individual-alerts release.' }
$release=Get-Content -Raw -LiteralPath $pointer | ConvertFrom-Json
if ($release.target -ne $Target -or $release.run -notmatch '^[a-f0-9]{32}$') { throw 'Invalid deployed release pointer.' }
& (Join-Path $reuseRoot 'backend\.venv\Scripts\python.exe') (Join-Path $PSScriptRoot 'deploy_individual_alerts.py') start --target $Target --run $release.run
if ($LASTEXITCODE -ne 0) { throw 'Current release did not start; review deployment receipt.' }
