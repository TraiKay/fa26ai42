param([ValidateRange(1,10000)][int]$MaxFrames=120)
$ErrorActionPreference='Stop'
$reuseRoot=(Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$model=Join-Path $reuseRoot 'models\yolov8n-vehicle.pt'
$expected='cc2802a8ebab88e0d349765b94eda03015f99ed82d998abac2a02b403e399533'
if ((Get-FileHash -LiteralPath $model -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expected) { throw 'YOLOv8 copied weights differ from verified original.' }
$image='fa26ai42-task04-policy:20261126'
$imageId='sha256:bc93d6f09d8de7c5e2596e5ddff7f89c2b97a3da7e3cabef3b62fbf61154e65f'
$actual=docker image inspect $image --format '{{.Id}}'
if ($LASTEXITCODE -ne 0 -or $actual.Trim() -ne $imageId) { throw 'Existing AI image does not match verified runtime.' }
$runId=[DateTime]::UtcNow.ToString('yyyyMMddHHmmss')+'_'+[Guid]::NewGuid().ToString('N').Substring(0,8)
$runtime=Join-Path $reuseRoot "ai-worker\.runtime\legacy-yolov8\$runId"
New-Item -ItemType Directory -Path $runtime -Force | Out-Null
$container='legacy-yolov8-smoke-'+$runId
$videos=@(Get-ChildItem -LiteralPath (Join-Path $reuseRoot 'media\samples') -Filter '*.mp4' | Sort-Object Name | Select-Object -First 2)
if ($videos.Count -ne 2) { throw 'Two existing development sample MP4s required.' }
$argsList=@('run','--name',$container,'--gpus','all','--network','none','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges:true','--tmpfs','/tmp',
    '--env','YOLO_CONFIG_DIR=/tmp/ultralytics','--env','PYTHONIOENCODING=utf-8','--env','PYTHONPATH=/workspace/ai-worker',
    '--mount',"type=bind,source=$reuseRoot\models,target=/models,readonly",
    '--mount',"type=bind,source=$reuseRoot\media\samples,target=/samples,readonly",
    '--mount',"type=bind,source=$reuseRoot\config,target=/smoke-config,readonly",
    '--mount',"type=bind,source=$reuseRoot\ai-worker\scripts,target=/smoke-tools,readonly",
    '--mount',"type=bind,source=$runtime,target=/output",
    '--entrypoint','python',$image,'/smoke-tools/legacy_yolov8_smoke.py','--model','/models/yolov8n-vehicle.pt',
    '--config','/smoke-config/ai.yaml','--sha256',$expected,'--max-frames',[string]$MaxFrames,'--output','/output','--videos')
foreach ($video in $videos) { $argsList+=('/samples/'+$video.Name) }
try {
    & docker @argsList *> (Join-Path $runtime 'docker.log')
    if ($LASTEXITCODE -ne 0) { Get-Content -LiteralPath (Join-Path $runtime 'docker.log') -Tail 20; throw 'Legacy YOLOv8 smoke failed; artifacts/container retained.' }
    $report=Get-Content -LiteralPath (Join-Path $runtime 'result.json') -Raw | ConvertFrom-Json
    if (-not $report.passed) { throw 'Incomplete YOLOv8 smoke report.' }
    [ordered]@{run_id=$runId;container=$container;image=$image;image_id=$imageId;max_frames=$MaxFrames;production_touched=$false} |
        ConvertTo-Json | Set-Content -LiteralPath (Join-Path $runtime 'run.json') -Encoding UTF8
    Get-Content -LiteralPath (Join-Path $runtime 'docker.log') -Tail 6
} finally {
    $runtime | Set-Content -LiteralPath (Join-Path $reuseRoot 'ai-worker\.runtime\legacy-yolov8-current.txt') -Encoding UTF8
    Write-Output "YOLOv8 artifacts retained: $runtime"
}
