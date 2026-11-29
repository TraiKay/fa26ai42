param([Parameter(Mandatory=$true)][string]$ImageManifest, [string]$ArchivePath)
$ErrorActionPreference='Stop'
$manifestPath=(Resolve-Path -LiteralPath $ImageManifest).Path
$partsRoot=Split-Path -Parent $manifestPath
$manifest=Get-Content -Raw -LiteralPath $manifestPath | ConvertFrom-Json
if ($manifest.format -ne 'gzip-concatenated-binary-parts' -or $manifest.docker_export_exit_code -ne 0 -or -not $manifest.gzip_crc_verified) { throw 'Image export manifest is not a completed verified export.' }
if (-not $manifest.parts -or @($manifest.parts).Count -eq 0) { throw 'Image manifest has no parts.' }
$seen=@{}
$expectedIndex=1
foreach ($part in $manifest.parts) {
    if ($part.name -notmatch '\.part[0-9]{3}$' -or [IO.Path]::GetFileName($part.name) -ne $part.name -or $part.name.Contains(':') -or $seen.ContainsKey($part.name)) { throw 'Unsafe or repeated image part filename.' }
    if ($part.name -notmatch ('\.part'+('{0:D3}' -f $expectedIndex)+'$')) { throw 'Image parts are out of order.' }
    $expectedIndex++
    $seen[$part.name]=$true
    $path=Join-Path $partsRoot $part.name
    $item=Get-Item -LiteralPath $path
    if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'Image part must be a regular file.' }
    if ($item.Length -ne $part.bytes -or (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant() -ne $part.sha256) { throw ('Image part differs from export manifest: '+$part.name) }
}
if (-not $ArchivePath) { $ArchivePath=Join-Path $partsRoot 'FA26AI42-imported-images.tar.gz' }
$archiveFull=[IO.Path]::GetFullPath($ArchivePath)
if (Test-Path -LiteralPath $archiveFull) { throw 'Joined archive already exists; no file will be overwritten. Choose another ArchivePath or load your verified existing archive directly.' }
$output=[IO.File]::Open($archiveFull,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None)
try {
    foreach ($part in $manifest.parts) {
        $partInput=[IO.File]::OpenRead((Join-Path $partsRoot $part.name))
        try { $partInput.CopyTo($output,1048576) } finally { $partInput.Dispose() }
    }
} finally { $output.Dispose() }
if ((Get-Item -LiteralPath $archiveFull).Length -ne $manifest.compressed_bytes) { throw 'Joined archive size differs from verified export.' }
& docker load --input $archiveFull
if ($LASTEXITCODE -ne 0) { throw 'Docker image import failed. Archive and parts are retained for review.' }
foreach ($pin in $manifest.images) {
    $actual=& docker image inspect $pin.tag --format '{{.Id}}' 2>$null
    if ($LASTEXITCODE -ne 0 -or $actual.Trim() -ne $pin.id) { throw ('Imported image differs from manifest: '+$pin.role) }
}
Write-Output 'Verified image parts imported. Joined archive and parts are retained; only the owner decides when to delete them.'
