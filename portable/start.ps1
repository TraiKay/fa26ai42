param([string]$ImageArchive,[string]$ImageManifest)
$ErrorActionPreference='Stop'
if (-not (Test-Path -LiteralPath (Join-Path $PSScriptRoot '.env'))) { throw 'Run setup.ps1 first.' }
$pins=Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot 'image-pins.json') | ConvertFrom-Json
if ($ImageArchive -and $ImageManifest) { throw 'Choose ImageArchive or ImageManifest, not both.' }
if ($ImageManifest) {
    & (Join-Path $PSScriptRoot 'import-images.ps1') -ImageManifest $ImageManifest
}
if ($ImageArchive) {
    $archive=(Resolve-Path -LiteralPath $ImageArchive).Path
    & docker load --input $archive
    if ($LASTEXITCODE -ne 0) { throw 'Image import failed.' }
}
foreach ($pin in $pins.images) {
    $actual=& docker image inspect $pin.tag --format '{{.Id}}' 2>$null
    if ($LASTEXITCODE -ne 0 -or $actual.Trim() -ne $pin.id) { throw ('Required image is missing or has a different ID: '+$pin.tag+'. Load the supplied images.tar.gz first.') }
}
$model=Join-Path $PSScriptRoot 'models/yolov10n.pt'
if ((Get-FileHash -LiteralPath $model -Algorithm SHA256).Hash.ToLowerInvariant() -ne 'a57ea97558a90704b173e9b3f67bc5df960d37257b0e25c3ec05ce90acd538bc') { throw 'Model differs from the verified supplied weights.' }
& docker compose --project-directory $PSScriptRoot --env-file (Join-Path $PSScriptRoot '.env') -f (Join-Path $PSScriptRoot 'compose.yaml') up -d --no-build --pull never --wait --wait-timeout 240
if ($LASTEXITCODE -ne 0) { throw 'Some services did not become healthy. Use docker compose ps/logs with this same .env and compose.yaml; do not remove volumes.' }
Write-Output 'All services started. Sign in as admin using your locally configured password, then add cameras and draw ROIs.'
