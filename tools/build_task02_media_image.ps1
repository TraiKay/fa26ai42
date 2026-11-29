$ErrorActionPreference = 'Stop'
$reuseRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$sourceImage = docker inspect --format '{{.Config.Image}}' fa26ai42-wall-preview-ai-worker-1
if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($sourceImage)) { throw 'Không tìm được image dependency hiện có.' }
$sourceId = docker image inspect --format '{{.Id}}' $sourceImage
if ($LASTEXITCODE -ne 0) { throw 'Image nguồn không có trong cache local.' }
$testTag = 'fa26ai42-task02-media:20261125'
docker build --file (Join-Path $reuseRoot 'infra\refresh-ai.Dockerfile') --build-arg "AI_RUNTIME_IMAGE=$sourceImage" --tag $testTag $reuseRoot
if ($LASTEXITCODE -ne 0) { throw 'Build image test FFmpeg thất bại.' }
$testId = docker image inspect --format '{{.Id}}' $testTag
if ($LASTEXITCODE -ne 0) { throw 'Không đọc được image test.' }
$manifestPath = Join-Path $reuseRoot 'ai-worker\.runtime\task02-media-image.json'
@{ source_image = $sourceImage.Trim(); source_id = $sourceId.Trim(); test_tag = $testTag; test_id = $testId.Trim(); ffmpeg_package = '7:5.1.9-0+deb12u1' } | ConvertTo-Json | Set-Content -LiteralPath $manifestPath -Encoding UTF8
Write-Output "Task 2 test image: $testTag"
