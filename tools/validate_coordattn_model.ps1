param([ValidateRange(1,10000)][int]$MaxFrames=120,[switch]$AllBusiness,[switch]$BehaviorTracking)
$ErrorActionPreference='Stop'
$reuseRoot=(Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$expected='a57ea97558a90704b173e9b3f67bc5df960d37257b0e25c3ec05ce90acd538bc'
if((Get-FileHash -LiteralPath (Join-Path $reuseRoot 'models\yolov10n.pt') -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expected) { throw 'CoordAttn candidate weights changed.' }
$image='fa26ai42-task04-policy:20261126'
if((docker image inspect $image --format '{{.Id}}').Trim() -ne 'sha256:bc93d6f09d8de7c5e2596e5ddff7f89c2b97a3da7e3cabef3b62fbf61154e65f') { throw 'AI runtime image differs.' }
$runId=[DateTime]::UtcNow.ToString('yyyyMMddHHmmss')+'_'+[Guid]::NewGuid().ToString('N').Substring(0,8)
$runtime=Join-Path $reuseRoot "ai-worker\.runtime\coordattn-video\$runId"
foreach($name in @('','media','cache')) { New-Item -ItemType Directory -Force -Path (Join-Path $runtime $name) | Out-Null }
$container='coordattn-video-'+$runId
$mediaVolume='coordattn-video-media-'+$runId
docker volume create --label 'fa26ai42.test=coordattn' $mediaVolume | Out-Null
if($LASTEXITCODE -ne 0) { throw 'Isolated native media volume unavailable.' }
$samples=@(Get-ChildItem -LiteralPath (Join-Path $reuseRoot 'media\samples') -Filter '*.mp4' | Sort-Object Name | Select-Object -First 2)
$business=@(Get-ChildItem -LiteralPath (Join-Path $reuseRoot 'media\simulation-business') -Filter '*.mp4' | Sort-Object Name)
if(-not $AllBusiness) { $business=@($business | Select-Object -Last 1) }
if($samples.Count -ne 2 -or -not $business) { throw 'Existing development videos required.' }
$argsList=@('run','--name',$container,'--gpus','all','--network','none','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges:true','--tmpfs','/tmp',
 '--env','YOLO_CONFIG_DIR=/tmp/ultralytics','--env','PYTHONIOENCODING=utf-8','--env','PYTHONPATH=/workspace/ai-worker',
 '--env','MEDIA_ROOT=/workspace/media','--env','VIDEO_ROOT=/workspace/media','--env','REDIS_EVENT_STREAM=offline-only',
 '--env','REDIS_LIVE_FRAME_PREFIX=offline-live','--env','LIVE_FRAME_MAX_PUBLISH_FPS=15',
 '--mount',"type=bind,source=$reuseRoot\models,target=/workspace/models,readonly",
 '--mount',"type=bind,source=$reuseRoot\config,target=/workspace/config,readonly",
 '--mount',"type=bind,source=$reuseRoot\ai-worker\app,target=/workspace/ai-worker/app,readonly",
 '--mount',"type=bind,source=$reuseRoot\ai-worker\scripts,target=/smoke-tools,readonly",
 '--mount',"type=bind,source=$runtime,target=/output",
 '--mount',"type=volume,source=$mediaVolume,target=/workspace/media",
 '--mount',"type=bind,source=$runtime\cache,target=/workspace/ai-worker/.runtime",
 '--mount',"type=bind,source=$reuseRoot\media\samples,target=/workspace/media/samples,readonly",
 '--mount',"type=bind,source=$reuseRoot\media\simulation-business,target=/workspace/media/simulation-business,readonly",
 '--entrypoint','python',$image,'/smoke-tools/smoke_coordattn_model.py','--output','/output','--sha256',$expected,'--max-frames',[string]$MaxFrames,'--videos')
if($BehaviorTracking) { $argsList=@('run','--env','ENABLE_BEHAVIOR_TRACKING=1') + $argsList[1..($argsList.Count-1)] }
foreach($sample in $samples) { $argsList+=('samples/'+$sample.Name) }
foreach($video in $business) { $argsList+=('simulation-business/'+$video.Name) }
try {
 & docker @argsList *> (Join-Path $runtime 'docker.log')
 if($LASTEXITCODE -ne 0) { Get-Content -LiteralPath (Join-Path $runtime 'docker.log') -Tail 22; throw 'CoordAttn offline video failed; keep worker unchanged.' }
 foreach($name in @('events','live','config-snapshots')) {
   docker cp ($container+':/workspace/media/'+$name) (Join-Path $runtime 'media') | Out-Null
   if($LASTEXITCODE -ne 0) { throw 'Could not preserve completed media artifacts.' }
 }
 $report=Get-Content -LiteralPath (Join-Path $runtime 'result.json') -Raw | ConvertFrom-Json
 if(-not $report.passed) { throw 'Incomplete video result.' }
 [ordered]@{run_id=$runId;container=$container;media_volume=$mediaVolume;media_storage='isolated Docker named volume, same type as production';production_accessed=$false;image=$image;max_frames=$MaxFrames;behavior_tracking=[bool]$BehaviorTracking} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $runtime 'run.json') -Encoding UTF8
 Get-Content -LiteralPath (Join-Path $runtime 'docker.log') -Tail 8
} finally {
 $pointer = if($BehaviorTracking) { 'behavior-tracking-video-current.txt' } else { 'coordattn-video-current.txt' }
 $runtime | Set-Content -LiteralPath (Join-Path $reuseRoot "ai-worker\.runtime\$pointer") -Encoding UTF8
 Write-Output "CoordAttn video artifacts retained: $runtime"
}
