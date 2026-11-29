$ErrorActionPreference = 'Stop'
$reuseRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$sourceManifest = Get-Content -LiteralPath (Join-Path $reuseRoot 'ai-worker\.runtime\task02-media-image.json') -Raw | ConvertFrom-Json
$sourceTag = 'fa26ai42-task02-media:20261125'
$sourceId = docker image inspect --format '{{.Id}}' $sourceTag
if ($LASTEXITCODE -ne 0 -or $sourceId.Trim() -ne $sourceManifest.test_id) { throw 'The verified Task 2 image is required.' }
$testTag = 'fa26ai42-task04-policy:20261126'
docker build --network none --file (Join-Path $reuseRoot 'infra\refresh-task04-ai.Dockerfile') --build-arg "AI_RUNTIME_IMAGE=$sourceTag" --tag $testTag $reuseRoot
if ($LASTEXITCODE -ne 0) { throw 'Task 4 code/config image build failed.' }
$testId = docker image inspect --format '{{.Id}}' $testTag
if ($LASTEXITCODE -ne 0) { throw 'Test image ID unavailable.' }
$runRoot = Join-Path $reuseRoot ('ai-worker\.runtime\task04-linux-' + [DateTime]::UtcNow.ToString('yyyyMMddHHmmss'))
New-Item -ItemType Directory -Force -Path $runRoot | Out-Null
$runRoot = (Resolve-Path -LiteralPath $runRoot).Path
Copy-Item -LiteralPath (Join-Path $reuseRoot 'ai-worker\scripts\smoke_policy_config_v2.py') -Destination (Join-Path $runRoot 'policy.py')
Copy-Item -LiteralPath (Join-Path $reuseRoot 'ai-worker\scripts\smoke_event_media.py') -Destination (Join-Path $runRoot 'media.py')
Copy-Item -LiteralPath (Join-Path $reuseRoot 'docs\contracts\examples\event-start-v1.json') -Destination (Join-Path $runRoot 'event-fixture.json')
$containerBase = 'fa26ai42-task04-' + [DateTime]::UtcNow.ToString('yyyyMMddHHmmss')
docker run --name ($containerBase + '-policy') --network none --env PYTHONPATH=/workspace/ai-worker --mount "type=bind,source=$runRoot,target=/validation" --entrypoint python $testTag /validation/policy.py --config /workspace/config/events.yaml
if ($LASTEXITCODE -ne 0) { throw 'Linux v2 policy smoke failed.' }
docker run --name ($containerBase + '-media') --network none --env PYTHONPATH=/workspace/ai-worker --mount "type=bind,source=$runRoot,target=/validation" --entrypoint python $testTag /validation/media.py --output-root /validation --config /workspace/config/events.yaml --fixture /validation/event-fixture.json
if ($LASTEXITCODE -ne 0) { throw 'Linux media regression failed.' }
$inventoryCode = 'import importlib.metadata as m,json; print(json.dumps(sorted((d.metadata["Name"],d.version) for d in m.distributions())))'
[IO.File]::WriteAllText((Join-Path $runRoot 'inventory.py'),$inventoryCode,[Text.UTF8Encoding]::new($false))
$beforePython = docker run --name ($containerBase + '-python-before') --network none --mount "type=bind,source=$runRoot,target=/validation" --entrypoint python $sourceTag /validation/inventory.py
if ($LASTEXITCODE -ne 0) { throw 'Source Python inventory unavailable.' }
$afterPython = docker run --name ($containerBase + '-python-after') --network none --mount "type=bind,source=$runRoot,target=/validation" --entrypoint python $testTag /validation/inventory.py
if ($LASTEXITCODE -ne 0 -or $beforePython -ne $afterPython) { throw 'Python dependency inventory changed unexpectedly.' }
$beforeOs = docker run --name ($containerBase + '-os-before') --network none --entrypoint dpkg-query $sourceTag -W '-f=${binary:Package}=${Version}\n'
if ($LASTEXITCODE -ne 0) { throw 'Source OS inventory unavailable.' }
$afterOs = docker run --name ($containerBase + '-os-after') --network none --entrypoint dpkg-query $testTag -W '-f=${binary:Package}=${Version}\n'
if ($LASTEXITCODE -ne 0 -or (Compare-Object $beforeOs $afterOs)) { throw 'OS dependency inventory changed unexpectedly.' }
$afterPython | Set-Content -LiteralPath (Join-Path $runRoot 'python-packages.json') -Encoding UTF8
$afterOs | Set-Content -LiteralPath (Join-Path $runRoot 'os-packages.txt') -Encoding UTF8
$manifest = @{source_tag=$sourceTag;source_id=$sourceId.Trim();test_tag=$testTag;test_id=$testId.Trim();artifacts=$runRoot;python_dependencies_unchanged=$true;os_dependencies_unchanged=$true;network='none'}
$manifest | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $reuseRoot 'ai-worker\.runtime\task04-image.json') -Encoding UTF8
$mediaReport = Get-Content -LiteralPath (Join-Path $runRoot 'media-report.json') -Raw | ConvertFrom-Json
node (Join-Path $reuseRoot 'frontend\tools\check_event_clip.mjs') (Join-Path $runRoot $mediaReport.clip_path)
if ($LASTEXITCODE -ne 0) { throw 'Chrome Linux clip playback/seek failed.' }
$inventoryPath = Join-Path $reuseRoot 'requirement.txt'
$inventoryText = Get-Content -LiteralPath $inventoryPath -Raw -Encoding UTF8
$imageBlock = @"
# BEGIN TASK04_IMAGE
task04_ai_source_image=$sourceTag
task04_ai_source_id=$($sourceId.Trim())
task04_ai_test_image=$testTag
task04_ai_test_id=$($testId.Trim())
task04_ai_python_dependencies_unchanged=true
task04_ai_os_dependencies_unchanged=true
task04_ai_validation_network=none
# END TASK04_IMAGE
"@
if ($inventoryText -match '(?s)# BEGIN TASK04_IMAGE\r?\n.*?# END TASK04_IMAGE') {
    $inventoryText = [regex]::Replace($inventoryText,'(?s)# BEGIN TASK04_IMAGE\r?\n.*?# END TASK04_IMAGE',$imageBlock.TrimEnd())
} else { $inventoryText = $inventoryText.TrimEnd() + "`r`n`r`n" + $imageBlock }
[IO.File]::WriteAllText($inventoryPath,$inventoryText,[Text.UTF8Encoding]::new($false))
Write-Output "Task 4 Linux code/config image passed: $testTag"
