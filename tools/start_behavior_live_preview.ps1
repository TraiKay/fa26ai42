$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$id = [Guid]::NewGuid().ToString('N')
$project = 'fa26ai42-behavior-ui-' + $id.Substring(0, 10)
$used = @(Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty LocalPort)
$port = 18110..18130 | Where-Object { $_ -notin $used } | Select-Object -First 1
if (-not $port) { throw 'No free behavior UI preview port.' }
$origin = "http://127.0.0.1:$port"
$folder = Join-Path $root "infra\.runtime\behavior-ui\$id"
$dist = ".runtime/behavior-ui/$id/dist"
$envFile = Join-Path $folder 'preview.env'
$videos = @(Get-ChildItem -LiteralPath (Join-Path $root 'media\simulation-business') -Filter '*.mp4' -File | Sort-Object Length -Descending)
if ($videos.Count -ne 5) { throw 'Expected the five copied development videos.' }

New-Item -ItemType Directory -Path $folder | Out-Null
$settings = [ordered]@{
    WEB_PORT = [string]$port
    BEHAVIOR_LIVE_DIST = "./frontend/$dist"
    DATABASE_PASSWORD = [Guid]::NewGuid().ToString('N')
    JWT_SECRET = [Guid]::NewGuid().ToString('N') + [Guid]::NewGuid().ToString('N')
    BOOTSTRAP_ADMIN_USERNAME = 'behavior-preview'
    BOOTSTRAP_ADMIN_PASSWORD = [Guid]::NewGuid().ToString('N')
    VITE_API_BASE_URL = '/api/v1'
    VITE_ENABLE_BEHAVIORS = '1'
    VITE_LIVE_FRAME_POLL_MS = '125'
}
$settings.GetEnumerator() | ForEach-Object { "$($_.Key)=$($_.Value)" } |
    Set-Content -LiteralPath $envFile -Encoding ASCII

$compose = @(
    'compose', '--project-directory', $root, '--env-file', $envFile, '-p', $project,
    '-f', (Join-Path $root 'compose.yaml'), '-f', (Join-Path $root 'infra\behavior-live-preview.yaml')
)
$saved = @{}
function Compose-Step {
    & docker @compose @args
    if ($LASTEXITCODE -ne 0) { throw "Docker Compose step failed for $project" }
}
function Write-TestApi($Path, $Body, $Token) {
    $headers = @{}
    if ($Token) { $headers.Authorization = "Bearer $Token" }
    $request = @{
        Method = 'POST'; Uri = "$origin/api/v1$Path"; Headers = $headers; TimeoutSec = 10
        ContentType = 'application/json; charset=utf-8'; Body = ($Body | ConvertTo-Json -Depth 18 -Compress)
    }
    Invoke-RestMethod @request
}

try {
    foreach ($key in $settings.Keys) {
        $saved[$key] = [Environment]::GetEnvironmentVariable($key)
        [Environment]::SetEnvironmentVariable($key, $settings[$key])
    }
    Push-Location (Join-Path $root 'frontend')
    try {
        npm run build -- --outDir $dist
        if ($LASTEXITCODE -ne 0) { throw 'Could not build the preview bundle.' }
    } finally { Pop-Location }

    Compose-Step config --quiet
    Compose-Step up -d --no-build --pull never --wait --wait-timeout 180 frontend event-consumer
    $auth = Write-TestApi '/auth/token' @{
        username = $settings.BOOTSTRAP_ADMIN_USERNAME
        password = $settings.BOOTSTRAP_ADMIN_PASSWORD
    }
    $token = $auth.access_token
    if (-not $token) { throw 'Preview authentication failed.' }

    Write-TestApi '/config-revisions' @{
        scope = 'global'; scope_public_id = $null; expected_revision = 0; config_version = '2.1.0'
        config = @{
            media = @{ snapshot_enabled = $false; clip_enabled = $false }
            behaviors = @{ gathering = @{ enabled = $true } }
        }
    } $token | Out-Null

    $cameras = @()
    for ($i = 0; $i -lt 8; $i++) {
        $file = $videos[$i % $videos.Count]
        $camera = Write-TestApi '/cameras' @{
            name = ('CAM {0:D2} · Video thử' -f ($i + 1))
            source_type = 'file'; source_uri = "simulation-business/$($file.Name)"; enabled = $true
        } $token
        $roi = Write-TestApi "/cameras/$($camera.public_id)/rois" @{
            name = 'Vùng thử'; rule_type = 'intrusion'; enabled = $true
            coordinate_space = @{ mode = 'normalized'; width = 1; height = 1 }
            polygon = @(@(0.2,0.22), @(0.86,0.22), @(0.86,0.92), @(0.2,0.92))
            groups_watched = @('people'); groups_forbidden = @(); rule_parameters = @{}
        } $token
        $cameras += @{ camera_id = $camera.public_id; name = $camera.name; roi_id = $roi.public_id; source = $file.Name }
    }
    [ordered]@{id=$id;project=$project;origin=$origin;port=$port;poll_ms=125;cameras=$cameras;synthetic=$false} |
        ConvertTo-Json -Depth 10 | Set-Content -LiteralPath (Join-Path $folder 'preview.json') -Encoding UTF8
    $folder | Set-Content -LiteralPath (Join-Path $root 'infra\.runtime\behavior-ui-current.txt') -Encoding UTF8
    Compose-Step up -d --no-build --pull never --wait --wait-timeout 180 ai-worker
    Write-Output "Behavior UI preview ready at $origin/live"
    Write-Output "Test artifacts: $folder"
} finally {
    foreach ($key in $saved.Keys) { [Environment]::SetEnvironmentVariable($key, $saved[$key]) }
}
