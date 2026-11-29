param([ValidateRange(1024,65535)][int]$WebPort=18082,
      [ValidatePattern('^[a-z0-9][a-z0-9_-]{2,60}$')][string]$Project='fa26ai42-handover',
      [switch]$NonInteractive)
$ErrorActionPreference='Stop'
if ($Project -in @('fa26ai42-wall-preview','fa26ai42-rule-check-6c3442cd07')) { throw 'Use a NEW project name for a fresh installation.' }
$destination=Join-Path $PSScriptRoot '.env'
if (Test-Path -LiteralPath $destination) { throw '.env already exists. Keep it for the existing installation; do not regenerate its secrets.' }
function New-RandomSecret {
    $bytes=New-Object byte[] 32
    $rng=[Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    return ([BitConverter]::ToString($bytes)).Replace('-','').ToLowerInvariant()
}
if ($NonInteractive) { $adminPassword=New-RandomSecret }
else {
    $secure=Read-Host 'Admin password (12+ characters, no spaces, quotes, # or $)' -AsSecureString
    $pointer=[Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try { $adminPassword=[Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer) }
    if ($adminPassword.Length -lt 12 -or $adminPassword -match '[\s"''#$]') { throw 'Choose a password with 12+ characters without spaces, quotes, # or $.' }
}
$values=@(('COMPOSE_PROJECT_NAME='+$Project),('WEB_PORT='+$WebPort),('DATABASE_PASSWORD='+(New-RandomSecret)),
 ('JWT_SECRET='+(New-RandomSecret)),'BOOTSTRAP_ADMIN_USERNAME=admin',('BOOTSTRAP_ADMIN_PASSWORD='+$adminPassword),
 ('DASHBOARD_PUBLIC_BASE_URL=http://127.0.0.1:'+$WebPort))
[IO.File]::WriteAllLines($destination,$values,[Text.UTF8Encoding]::new($false))
if ($NonInteractive) {
    [IO.File]::WriteAllText((Join-Path $PSScriptRoot '.admin-credentials.local.txt'),"Username: admin`r`nPassword: $adminPassword`r`n",[Text.UTF8Encoding]::new($false))
    Write-Output 'Generated credentials are in .admin-credentials.local.txt on THIS machine. Keep this local file private.'
}
New-Item -ItemType Directory -Force -Path (Join-Path $PSScriptRoot 'videos') | Out-Null
Write-Output "Created local .env. Dashboard: http://127.0.0.1:$WebPort ; username: admin"
