"""Copy approved camera/ROI/config/channel state, retain main users and start fresh history."""
from copy import deepcopy
from pathlib import Path
import json
from uuid import uuid4
import reset_alert_history as h

TABLES=('cameras','rois','alert_channels','config_revisions')
SOURCE='fa26ai42-rule-check-6c3442cd07-postgres-1'
TARGET='fa26ai42-wall-preview-postgres-1'

def rows(container,table):
    assert table in TABLES
    return json.loads(h.sql(container,f"SELECT coalesce(json_agg(r ORDER BY id),'[]') FROM public.\"{table}\" r"))

def statement(data,actor):
    commands=['BEGIN',"SET LOCAL lock_timeout='10s'",'SET LOCAL standard_conforming_strings=on',h.truncate_statement().split('TRUNCATE TABLE ')[1].split('; COMMIT')[0]]
    commands[-1]='TRUNCATE TABLE '+', '.join('public."'+name+'"' for name in sorted(h.HISTORY|set(TABLES)))+' CONTINUE IDENTITY RESTRICT'
    for table in TABLES:
        records=deepcopy(data[table])
        for record in records:
            for field in ('created_by_user_id','deleted_by_user_id'):
                if record.get(field) is not None:record[field]=actor
        if not records:continue
        columns=', '.join('"'+key.replace('"','""')+'"' for key in records[0])
        value=json.dumps(records,ensure_ascii=False).replace("'","''")
        commands.append(f"INSERT INTO public.\"{table}\" ({columns}) OVERRIDING SYSTEM VALUE SELECT {columns} FROM jsonb_populate_recordset(NULL::public.\"{table}\",'{value}'::jsonb)")
        commands.append(f"SELECT setval(pg_get_serial_sequence('public.{table}','id'),GREATEST(coalesce((SELECT max(id) FROM public.\"{table}\"),1),coalesce(pg_sequence_last_value(pg_get_serial_sequence('public.{table}','id')::regclass),1)),true)")
    commands.append('COMMIT')
    return ';\n'.join(commands)+';\n'

def prepare():
    folder=h.ROOT/'infra/.runtime/trial-setup-promotion'/uuid4().hex
    folder.mkdir(parents=True)
    data={table:rows(SOURCE,table) for table in TABLES}
    assert data=={table:rows(SOURCE,table) for table in TABLES},'Trial settings changed during snapshot'
    h.write(folder/'settings-private.json',data)
    h.write(folder/'manifest.json',{'state':'prepared','folder':str(folder),'source':SOURCE,'target':TARGET,'rows':{k:len(v) for k,v in data.items()}})
    print(str(folder))

def apply(folder):
    folder=Path(folder).resolve();assert folder.parent== (h.ROOT/'infra/.runtime/trial-setup-promotion').resolve()
    h.inventory('main',idle=True)
    manifest=h.read(folder/'manifest.json');assert manifest['state']=='prepared'
    data=h.read(folder/'settings-private.json')
    assert data=={table:rows(SOURCE,table) for table in TABLES},'Trial changed; prepare a fresh promotion snapshot'
    before_users=h.sql(TARGET,"SELECT md5(string_agg(row_to_json(r)::text,'' ORDER BY id)) FROM users r")
    actor=int(h.sql(TARGET,"SELECT id FROM users WHERE role='admin' AND is_active AND deleted_at IS NULL ORDER BY id LIMIT 1"))
    # Rehearse the exact import in a fresh clone of the latest, verified main backup.
    clone='fa26ai42_setup_rehearsal_'+uuid4().hex
    backup=h.run(['docker','exec',TARGET,'pg_dump','-U','fa26ai42','-d','fa26ai42','-Fc','--no-owner','--no-acl'])
    (folder/'before-import-private.dump').write_bytes(backup)
    h.run(['docker','exec',h.TEST_POSTGRES,'createdb','-U','fa26ai42_test','--template=template0',clone])
    h.run(['docker','exec','-i',h.TEST_POSTGRES,'pg_restore','-U','fa26ai42_test','-d',clone,'--no-owner','--no-acl','--exit-on-error','--single-transaction'],data=backup)
    sql=statement(data,actor).encode('utf-8')
    for container,user,database in [(h.TEST_POSTGRES,'fa26ai42_test',clone),(TARGET,'fa26ai42','fa26ai42')]:
        h.run(['docker','exec','-i',container,'psql','-X','-U',user,'-d',database,'-v','ON_ERROR_STOP=1','-q'],data=sql)
    assert before_users==h.sql(TARGET,"SELECT md5(string_agg(row_to_json(r)::text,'' ORDER BY id)) FROM users r"),'Main accounts changed'
    for table in TABLES:
        expected=deepcopy(data[table])
        for row in expected:
            for field in ('created_by_user_id','deleted_by_user_id'):
                if row.get(field) is not None:row[field]=actor
        assert rows(TARGET,table)==expected,'Imported settings differ: '+table
    assert all(h.sql(TARGET,f'SELECT count(*) FROM "{name}"')=='0' for name in h.HISTORY)
    manifest.update(state='imported',main_users_preserved=True,clone=clone,actor_mapping=actor,fresh_history=True)
    h.write(folder/'manifest.json',manifest)
    print('PASS settings import, clone verification, original main accounts and fresh history: '+str(folder))

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('phase',choices=['prepare','apply']);p.add_argument('--folder');a=p.parse_args()
    if a.phase=='prepare':prepare()
    else:assert a.folder;apply(a.folder)
