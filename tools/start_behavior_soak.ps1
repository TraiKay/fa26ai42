param(
    [ValidateRange(30,60)][int]$Minutes=30,
    [ValidateRange(30,1800)][int]$EightCameraSeconds=120,
    [switch]$CalibrationOnly
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$run = [Guid]::NewGuid().ToString('N')
$label = "behavior-soak-$run"
$output = Join-Path $root "ai-worker\.runtime\behavior-step6\$run"
$image = 'fa26ai42-task04-policy:20261126'
$redisName = 'fa26ai42-task65a-redis'
$testRedis = docker inspect --format '{{(index .NetworkSettings.Networks "bridge").IPAddress}}' $redisName
if ($LASTEXITCODE -ne 0 -or $testRedis -notmatch '^172\.(1[6-9]|2[0-9]|3[01])\.\d{1,3}\.\d{1,3}$') { throw 'Expected the existing isolated test Redis on the Docker bridge.' }
$imageId = docker image inspect --format '{{.Id}}' $image
if ($LASTEXITCODE -ne 0 -or $imageId -ne 'sha256:bc93d6f09d8de7c5e2596e5ddff7f89c2b97a3da7e3cabef3b62fbf61154e65f') {
    throw 'The tested AI image is unavailable.'
}
$videos = @(Get-ChildItem -LiteralPath (Join-Path $root 'media\simulation-business') -Filter '*.mp4' -File | Sort-Object Length -Descending)
if ($videos.Count -lt 4) { throw 'At least four previously copied development MP4s are required.' }
$cameras = @()
$overrides = @(@{scope='global';scope_public_id=$null;config=@{media=@{snapshot_enabled=$false;clip_enabled=$false}}})
for ($i = 0; $i -lt 8; $i++) {
    $cameraId = [Guid]::NewGuid().ToString()
    $roiId = [Guid]::NewGuid().ToString()
    $zone = @{
        public_id=$roiId; name='ROI thử toàn khung'; enabled=$true; rule_type='intrusion'
        polygon=@(@(0,0),@(1,0),@(1,1),@(0,1))
        coordinate_space=@{mode='normalized';width=1;height=1}
        groups_watched=@('people'); groups_forbidden=@(); rule_parameters=@{}
    }
    $cameras += @{
        public_id=$cameraId;name=('CAM {0:D2}' -f ($i+1));source_type='file'
        source_uri=$videos[$i % $videos.Count].Name;secret_ref=$null;rois=@($zone)
    }
    $overrides += @{
        scope='camera';scope_public_id=$cameraId;config=@{behaviors=@{gathering=@{enabled=$true}}}
    }
    $overrides += @{
        scope='roi';scope_public_id=$roiId;config=@{behaviors=@{near_moto=@{
            enabled=$true;schedules=@(@{days=@(1,2,3,4,5,6,7);start='00:00';end='23:59'})
        }}}
    }
}
New-Item -ItemType Directory -Path $output -Force | Out-Null
$manifest = @{
    run=$run;container=$label;volume="$label-media";image=$image;image_id=$imageId;redis_docker_ip=$testRedis
    config_key="$label-config";event_key="$label-event";live_prefix="$label-live"
    four_seconds=$(if ($CalibrationOnly) { 60 } else { $Minutes*60 })
    eight_seconds=$EightCameraSeconds;warmup_seconds=30;redis_db=14;calibration=[bool]$CalibrationOnly
    model_sha256=(Get-FileHash -LiteralPath (Join-Path $root 'models\yolov10n.pt')).Hash.ToLowerInvariant()
    worker_sha256=@{
        runtime=(Get-FileHash -LiteralPath (Join-Path $root 'ai-worker\app\runtime.py')).Hash.ToLowerInvariant()
        source=(Get-FileHash -LiteralPath (Join-Path $root 'ai-worker\app\video\source.py')).Hash.ToLowerInvariant()
        evidence=(Get-FileHash -LiteralPath (Join-Path $root 'ai-worker\app\media\evidence_manager.py')).Hash.ToLowerInvariant()
    }
    cameras=$cameras;overrides=$overrides
}
$manifest | ConvertTo-Json -Depth 18 | Set-Content -LiteralPath (Join-Path $output 'manifest.json') -Encoding UTF8
docker volume create --label 'fa26ai42.test=behavior-step6' "$label-media" | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Could not create the isolated evidence volume.' }
$runArgs = @(
    'run','--detach','--name',$label,'--label','fa26ai42.test=behavior-step6',
    '--gpus','all','--network','bridge','--cpus','6','--memory','3g','--read-only','--cap-drop','ALL',
    '--security-opt','no-new-privileges:true','--tmpfs','/tmp:rw,size=768m','--log-opt','max-size=32m','--log-opt','max-file=1',
    '--env',"REDIS_HOST=$testRedis",'--env','REDIS_PORT=6379','--env','REDIS_DATABASE=14',
    '--env',"REDIS_EVENT_STREAM=$label-event",'--env',"REDIS_LIVE_FRAME_PREFIX=$label-live",
    '--env',"WORKER_CONFIG_KEY=$label-config",'--env','HEARTBEAT_PATH=/tmp/worker-heartbeat',
    '--env','ENABLE_BEHAVIOR_TRACKING=1','--env','ENABLE_BEHAVIOR_OUTPUT=1','--env','SIMULATE_VIDEO_LOOP=1',
    '--env','LIVE_FRAME_MAX_PUBLISH_FPS=15','--env','OPENCV_FFMPEG_THREADS=1',
    '--env','MEDIA_ROOT=/workspace/media','--env','VIDEO_ROOT=/workspace/sources',
    '--mount',"type=bind,source=$root\ai-worker\app,target=/workspace/ai-worker/app,readonly",
    '--mount',"type=bind,source=$root\models,target=/workspace/models,readonly",
    '--mount',"type=bind,source=$root\config,target=/workspace/config,readonly",
    '--mount',"type=bind,source=$root\media\simulation-business,target=/workspace/sources,readonly",
    '--mount',"type=volume,source=$label-media,target=/workspace/media",
    '--tmpfs','/workspace/ai-worker/.runtime:rw,uid=10001,gid=10001,size=32m',
    $image
)
docker @runArgs
if ($LASTEXITCODE -ne 0) { throw 'The isolated AI worker did not start.' }
$output | Set-Content -LiteralPath (Join-Path $root 'ai-worker\.runtime\behavior-step6-current.txt') -Encoding UTF8
Write-Output "Behavior soak artifacts: $output"
& (Join-Path $root 'backend\.venv\Scripts\python.exe') (Join-Path $PSScriptRoot 'monitor_behavior_soak.py') (Join-Path $output 'manifest.json')
if ($LASTEXITCODE -ne 0) { throw 'Behavior soak did not complete. Inspect the retained logs.' }
