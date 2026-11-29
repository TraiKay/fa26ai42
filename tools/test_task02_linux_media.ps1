$ErrorActionPreference = 'Stop'
$reuseRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$validationRoot = Join-Path $reuseRoot 'ai-worker\.runtime\task02-linux-media'
New-Item -ItemType Directory -Force -Path $validationRoot | Out-Null
$validationRoot = (Resolve-Path -LiteralPath $validationRoot).Path
if (-not $validationRoot.StartsWith($reuseRoot + [IO.Path]::DirectorySeparatorChar)) { throw 'Sai thư mục test.' }
Copy-Item -LiteralPath (Join-Path $reuseRoot 'ai-worker\scripts\smoke_event_media.py') -Destination (Join-Path $validationRoot 'smoke_event_media.py')
Copy-Item -LiteralPath (Join-Path $reuseRoot 'docs\contracts\examples\event-start-v1.json') -Destination (Join-Path $validationRoot 'event-fixture.json')
$containerName = 'fa26ai42-task02-media-' + [DateTime]::UtcNow.ToString('yyyyMMddHHmmss')
docker run --name $containerName --network none --env PYTHONPATH=/workspace/ai-worker --mount "type=bind,source=$validationRoot,target=/validation" --entrypoint python fa26ai42-task02-media:20261125 /validation/smoke_event_media.py --output-root /validation --config /workspace/config/events.yaml --fixture /validation/event-fixture.json
if ($LASTEXITCODE -ne 0) { throw 'Linux H.264 smoke thất bại.' }
$packageList = docker exec fa26ai42-wall-preview-ai-worker-1 dpkg-query -W '-f=${binary:Package}=${Version}\n'
if ($LASTEXITCODE -ne 0) { throw 'Không đọc được inventory image nguồn.' }
$packageList | Set-Content -LiteralPath (Join-Path $validationRoot 'source-os-packages.txt') -Encoding UTF8
$inventoryName = $containerName + '-inventory'
$newPackageList = docker run --name $inventoryName --network none --entrypoint dpkg-query fa26ai42-task02-media:20261125 -W '-f=${binary:Package}=${Version}\n'
if ($LASTEXITCODE -ne 0) { throw 'Không đọc được inventory image test.' }
$newPackageList | Set-Content -LiteralPath (Join-Path $validationRoot 'test-os-packages.txt') -Encoding UTF8
Write-Output "Linux event media artifacts: $validationRoot"
