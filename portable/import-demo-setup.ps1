$ErrorActionPreference='Stop'
$projectLine=Get-Content -LiteralPath (Join-Path $PSScriptRoot '.env') | Where-Object {$_ -match '^COMPOSE_PROJECT_NAME='}
$project=$projectLine.Substring('COMPOSE_PROJECT_NAME='.Length)
if ($project -notmatch '^[a-z0-9][a-z0-9_-]{2,60}$' -or $project -in @('fa26ai42-wall-preview','fa26ai42-rule-check-6c3442cd07')) {throw 'Use this importer only for a NEW portable installation.'}
$code=@'
import sys,json
from sqlalchemy import text
from fa26ai42_backend.settings import get_settings
from fa26ai42_backend.db import create_database_engine
data=json.load(sys.stdin)
engine=create_database_engine(get_settings())
with engine.begin() as db:
    for name in ('cameras','rois','config_revisions','alert_channels','events','behavior_occurrences'):
        assert db.scalar(text('SELECT count(*) FROM '+name))==0, 'Installation must be empty; importer never overwrites existing settings/history'
    actor=db.scalar(text("SELECT id FROM users WHERE role='admin' AND is_active AND deleted_at IS NULL ORDER BY id LIMIT 1"))
    assert actor is not None
    for table in ('cameras','rois','alert_channels','config_revisions'):
        rows=data[table]
        if not rows:continue
        for row in rows:
            for field in ('created_by_user_id','deleted_by_user_id'):
                if row.get(field) is not None:row[field]=actor
        columns=','.join('"'+k+'"' for k in rows[0])
        db.execute(text('INSERT INTO '+table+' ('+columns+') OVERRIDING SYSTEM VALUE SELECT '+columns+' FROM jsonb_populate_recordset(NULL::'+table+',CAST(:payload AS jsonb))'),{'payload':json.dumps(rows)})
        db.execute(text("SELECT setval(pg_get_serial_sequence('"+table+"','id'),GREATEST((SELECT max(id) FROM "+table+"),1),true)"))
engine.dispose()
print('Imported 8 cameras, reviewed ROIs and settings; existing admin account retained.')
'@
$encoded=[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($code))
$entry="import base64;exec(base64.b64decode('$encoded'))"
$oldEncoding=$OutputEncoding
try {
    $OutputEncoding=[Text.UTF8Encoding]::new($false)
    Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $PSScriptRoot 'preset-layout.json') | & docker exec -i ($project+'-backend-1') python -c $entry
    if ($LASTEXITCODE -ne 0){throw 'Import failed; existing installation was not overwritten.'}
} finally {$OutputEncoding=$oldEncoding}
