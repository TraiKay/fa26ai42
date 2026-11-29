"""Read-only backup of trial60381, migrate/round-trip a new test DB clone."""
from datetime import UTC, datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.parse import quote
from uuid import uuid4

from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[1]
SOURCE = 'fa26ai42-rule-check-6c3442cd07-postgres-1'
TEST = 'fa26ai42-task65a-postgres'
OLD = 'e15e20261128'
NEW = 'f16e20261129'


def run(arguments, *, data=None, environment=None, cwd=None):
    result = subprocess.run(arguments, input=data, capture_output=True, env=environment, cwd=cwd)
    if result.returncode:
        raise RuntimeError('Operation failed: '+arguments[0]+' '+arguments[1])
    return result.stdout


def state():
    names = [f'{project}-{service}-1' for project in ('fa26ai42-wall-preview', 'fa26ai42-rule-check-6c3442cd07')
             for service in ('postgres','redis','backend','frontend','ai-worker','event-consumer','config-exporter')]
    names.append('fa26ai42-wall-preview-alert-worker-1')
    return run(['docker','inspect','--format','{{.Name}} {{.Id}} {{.Image}} {{.State.StartedAt}}',*names]).decode().splitlines()


def fingerprint(connection, columns=None):
    if columns is None:
        columns = {}
        rows = connection.execute(text("""SELECT c.table_name,c.column_name FROM information_schema.columns c
            JOIN information_schema.tables t USING (table_schema,table_name)
            WHERE c.table_schema='public' AND c.table_name<>'alembic_version' AND t.table_type='BASE TABLE'
            ORDER BY c.table_name,c.ordinal_position"""))
        for table, column in rows:
            if not re.fullmatch(r'[a-z_][a-z_0-9]*', table) or not re.fullmatch(r'[a-z_][a-z_0-9]*', column):
                raise RuntimeError('Unexpected database identifier')
            columns.setdefault(table, []).append(column)
    records = {}
    for table, names in columns.items():
        fields = ','.join('"'+name+'"' for name in names)
        count, digest = connection.execute(text(f"""SELECT count(*),md5(coalesce(string_agg(digest,'' ORDER BY digest),''))
            FROM (SELECT md5(row_to_json(r)::text) digest FROM (SELECT {fields} FROM public."{table}") r) rows""")).one()
        records[table] = {'rows':count, 'md5':digest}
    return columns, records


def main():
    import sys
    run_id = uuid4().hex
    database = 'fa26ai42_ia2_clone_'+run_id
    if not re.fullmatch(r'fa26ai42_ia2_clone_[a-f0-9]{32}', database):
        raise RuntimeError('Clone database guard failed')
    directory = ROOT/'backend/.runtime/individual-alerts-ia2'/run_id
    directory.mkdir(parents=True)
    before_state = state()
    revision = run(['docker','exec',SOURCE,'psql','-X','-U','fa26ai42','-d','fa26ai42','-Atc',
                    'SELECT version_num FROM alembic_version']).decode().strip()
    if revision != OLD:
        raise RuntimeError('Trial source is not expected e15. No source migration was attempted.')
    backup = run(['docker','exec',SOURCE,'pg_dump','-U','fa26ai42','-d','fa26ai42','-Fc','--no-owner','--no-acl'])
    (directory/'source-private.dump').write_bytes(backup)
    run(['docker','exec',TEST,'createdb','-U','fa26ai42_test',database])
    run(['docker','exec','-i',TEST,'pg_restore','-U','fa26ai42_test','-d',database,
         '--no-owner','--no-acl','--exit-on-error'],data=backup)
    password = run(['docker','exec',TEST,'printenv','POSTGRES_PASSWORD']).decode().strip()
    environment = {**os.environ, 'DATABASE_URL':f'postgresql+psycopg://fa26ai42_test:{quote(password,safe="")}@127.0.0.1:55432/{database}',
                   'PGOPTIONS':'-c search_path=public'}
    engine = create_engine(environment['DATABASE_URL'])
    with engine.connect() as connection:
        connection.execute(text("SET TIME ZONE 'UTC'"))
        columns, original = fingerprint(connection)
    def alembic(*arguments):
        run([sys.executable,'-m','alembic',*arguments], environment=environment, cwd=ROOT/'backend')
    alembic('upgrade',NEW)
    alembic('check')
    with engine.connect() as connection:
        connection.execute(text("SET TIME ZONE 'UTC'"))
        _, after = fingerprint(connection, columns)
        assert after == original, 'Original data changed during migration'
        assert connection.scalar(text('SELECT count(*) FROM events WHERE revision<>1 OR deleted_at IS NOT NULL OR deleted_by_user_id IS NOT NULL')) == 0
        assert connection.scalar(text('SELECT version_num FROM alembic_version')) == NEW
    alembic('downgrade',OLD)
    with engine.connect() as connection:
        connection.execute(text("SET TIME ZONE 'UTC'"))
        assert fingerprint(connection, columns)[1] == original, 'Original data changed during safe rollback'
    alembic('upgrade',NEW)
    alembic('check')
    with engine.connect() as connection:
        connection.execute(text("SET TIME ZONE 'UTC'"))
        assert fingerprint(connection, columns)[1] == original, 'Original data changed during re-upgrade'
    engine.dispose()
    assert state() == before_state, 'Source service inventory changed during rehearsal'
    result = {'status':'passed','checked_at':datetime.now(UTC).isoformat(), 'source_revision':OLD,
              'clone_revision':NEW,'clone_database':database,'backup_bytes':len(backup),'backup_sha256':sha256(backup).hexdigest(),
              'original_table_fingerprints':original,'old_columns_preserved':True,'safe_round_trip':True,
              'source_services_unchanged':True,'deleted_files':0,'sent_external_messages':0}
    (directory/'result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print('PASS IA2 clone migration, fingerprints and round-trip: '+str(directory/'result.json'))
    print('Preserved rows: '+json.dumps({table:record['rows'] for table,record in original.items()}))


if __name__ == '__main__':
    main()
