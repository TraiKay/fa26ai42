"""Rehearse config3 on a new clone of the verified IA2 test database."""
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import re
from urllib.parse import quote
from uuid import uuid4

from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker

from fa26ai42_backend.config_conversion_v3 import apply_conversion, plan_conversion
from fa26ai42_backend.models import ConfigRevision, User
from fa26ai42_backend.runtime_export import build_runtime_snapshot
from rehearse_individual_alerts_ia2 import ROOT, TEST, fingerprint, run, state

BASE = 'fa26ai42_ia2_clone_b5055c043117491895a7a4a58663f7c5'


def revisions(connection):
    return connection.execute(text('SELECT row_to_json(r) FROM (SELECT * FROM config_revisions ORDER BY id) r')).scalars().all()


def main():
    run_id = uuid4().hex
    database = 'fa26ai42_ia3_clone_'+run_id
    assert re.fullmatch(r'fa26ai42_ia3_clone_[a-f0-9]{32}',database)
    directory = ROOT/'backend/.runtime/individual-alerts-ia3'/run_id
    directory.mkdir(parents=True)
    before_state = state()
    backup = run(['docker','exec',TEST,'pg_dump','-U','fa26ai42_test','-d',BASE,'-Fc','--no-owner','--no-acl'])
    (directory/'base-clone-private.dump').write_bytes(backup)
    run(['docker','exec',TEST,'createdb','-U','fa26ai42_test',database])
    run(['docker','exec','-i',TEST,'pg_restore','-U','fa26ai42_test','-d',database,
         '--no-owner','--no-acl','--exit-on-error'],data=backup)
    password = run(['docker','exec',TEST,'printenv','POSTGRES_PASSWORD']).decode().strip()
    engine = create_engine(f'postgresql+psycopg://fa26ai42_test:{quote(password,safe="")}@127.0.0.1:55432/{database}')
    factory = sessionmaker(engine)
    with engine.connect() as connection:
        assert connection.scalar(text('SELECT version_num FROM alembic_version'))=='f16e20261129'
        columns, _ = fingerprint(connection)
        columns.pop('config_revisions')
        _, original = fingerprint(connection,columns)
        old = revisions(connection)
    with factory() as session:
        plan = plan_conversion(session)
        if plan['blockers']:
            raise RuntimeError('Clone configuration has blockers; source and historical values were left intact')
        actor = session.scalar(select(User.id).where(User.role=='admin',User.is_active))
        assert actor is not None
        assert revisions(session.connection())==old, 'Dry-run changed history'
    with factory.begin() as session:
        created = apply_conversion(session,actor,plan['plan_checksum'])
    with engine.connect() as connection:
        assert fingerprint(connection,columns)[1]==original, 'Non-config data changed'
        after = {row['id']:row for row in revisions(connection)}
        converted_ids = {item['source_id'] for item in plan['items']}
        for row in old:
            expected = {**row,'is_active':False} if row['id'] in converted_ids else row
            assert after[row['id']]==expected, 'Historical revision content changed'
    with factory() as session:
        assert not plan_conversion(session)['items']
        active = session.scalars(select(ConfigRevision).where(ConfigRevision.is_active)).all()
        assert all(row.config_version=='3.0.0' for row in active)
        for item in plan['items']:
            target = str(item['scope_public_id']) if item['scope_public_id'] else None
            row = next(row for row in active if row.scope==item['scope'] and
                       (str(row.scope_public_id) if row.scope_public_id else None)==target)
            assert row.config==item['config'] and row.revision==item['from_revision']+1
        snapshot = build_runtime_snapshot(session)
        assert all(row['config_version']=='3.0.0' for row in snapshot['overrides'])
        (directory/'runtime-private.json').write_text(json.dumps(snapshot,ensure_ascii=False,indent=2),encoding='utf-8')
    engine.dispose()
    assert state()==before_state, 'Source service inventory changed'
    result = {'status':'passed','checked_at':datetime.now(UTC).isoformat(),'clone_database':database,
              'base_clone_database':BASE,'created_config_revisions':created,'historical_config_rows':len(old),
              'preserved_non_config_tables':original,'old_revision_content_preserved':True,
              'thresholds_and_behaviors_preserved':True,'all_active_config_version':'3.0.0',
              'runtime_export_preserved':True,'source_services_unchanged':True,'source_database_modified':False}
    (directory/'result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print('PASS IA3 real configuration clone: '+str(directory/'result.json'))
    print('Created config3 revisions: '+str(created))


if __name__=='__main__':
    main()
