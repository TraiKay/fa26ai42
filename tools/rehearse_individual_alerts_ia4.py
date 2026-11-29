"""Read-only API3 rehearsal on a fresh clone of the verified config3 database."""
from datetime import UTC, datetime
import json
import re
import secrets
from time import perf_counter
from urllib.parse import quote
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker

from fa26ai42_backend.api.alerts import AlertFilters, filtered_scope
from fa26ai42_backend.main import create_app
from fa26ai42_backend.models import BehaviorOccurrence, Event, EventGroup, User
from fa26ai42_backend.security import AccessTokenSubject, create_access_token
from fa26ai42_backend.settings import Settings
from rehearse_individual_alerts_ia2 import ROOT, TEST, fingerprint, run, state

BASE='fa26ai42_ia3_clone_f4ffcb76e4f44bcfbba7477092ff195f'


class ReadOnlyBroker:
    def publish(self,*_):
        raise AssertionError('Read-only API rehearsal must not publish mutations')

    publish_behavior=publish


def main():
    identifier=uuid4().hex
    database='fa26ai42_ia4_clone_'+identifier
    assert re.fullmatch(r'fa26ai42_ia4_clone_[a-f0-9]{32}',database)
    directory=ROOT/'backend/.runtime/individual-alerts-ia4'/identifier
    directory.mkdir(parents=True)
    source_state=state()
    backup=run(['docker','exec',TEST,'pg_dump','-U','fa26ai42_test','-d',BASE,'-Fc','--no-owner','--no-acl'])
    (directory/'base-clone-private.dump').write_bytes(backup)
    run(['docker','exec',TEST,'createdb','-U','fa26ai42_test',database])
    run(['docker','exec','-i',TEST,'pg_restore','-U','fa26ai42_test','-d',database,
         '--no-owner','--no-acl','--exit-on-error'],data=backup)
    password=run(['docker','exec',TEST,'printenv','POSTGRES_PASSWORD']).decode().strip()
    engine=create_engine(f'postgresql+psycopg://fa26ai42_test:{quote(password,safe="")}@127.0.0.1:55432/{database}')
    factory=sessionmaker(engine,expire_on_commit=False)
    with engine.connect() as connection:
        connection.execute(text("SET TIME ZONE 'UTC'"))
        columns,original=fingerprint(connection)
    with factory() as session:
        admin=session.scalar(select(User).where(User.role=='admin',User.is_active,User.deleted_at.is_(None)))
        assert admin is not None
        subject=AccessTokenSubject(public_id=admin.public_id,username=admin.username,role=admin.role)
        events=session.scalars(select(Event)).all()
        behaviors=session.scalars(select(BehaviorOccurrence)).all()
        groups={row.id:row for row in session.scalars(select(EventGroup))}
        def hidden(event):
            if event.deleted_at is not None:
                return True
            group=event.group_id
            seen=set()
            while group is not None:
                if group in seen or group not in groups:
                    return True
                seen.add(group)
                current=groups[group]
                if current.deleted_at is not None:
                    return True
                group=current.merged_into_id
            return False
        expected_keys={('security_event',str(event.event_id)) for event in events} | {
            ('behavior_occurrence',str(item.occurrence_id)) for item in behaviors}
        visible=sum(not hidden(event) for event in events)+len(behaviors)
    settings=Settings(_env_file=None,jwt_secret=secrets.token_urlsafe(40),redis_host='127.0.0.1',
                      redis_port=56379,redis_database=13,dashboard_public_base_url='')
    token=create_access_token(subject,settings)
    app=create_app(settings=settings,engine=engine,session_factory=factory,event_update_broker=ReadOnlyBroker())
    requests=0
    start=perf_counter()
    with TestClient(app) as client:
        def get(path,params=None):
            nonlocal requests
            requests+=1
            response=client.get('/api/v1'+path,params=params,headers={'Authorization':'Bearer '+token})
            assert response.status_code==200,(path,response.status_code)
            return response.json()
        assert client.get('/api/v1/alerts').status_code==401
        assert get('/alerts/counts',{'chip':'all'})['all']==visible
        counts=get('/alerts/counts',{'chip':'all','include_hidden':True})
        assert counts['all']==len(expected_keys)
        observed=[]
        cursor=None
        pages=0
        while True:
            params={'chip':'all','include_hidden':True,'limit':100}
            if cursor:
                params['cursor']=cursor
            page=get('/alerts',params)
            pages+=1
            observed.extend(page['items'])
            cursor=page['next_cursor']
            if cursor is None:
                break
        actual=[(row['subject_type'],row['subject_id']) for row in observed]
        assert len(actual)==len(set(actual)) and set(actual)==expected_keys
        event_map={str(row.event_id):row for row in events}
        for row in observed:
            if row['subject_type']=='security_event':
                assert row['hidden']==hidden(event_map[row['event_id']])
        for source,total in [('security_event',len(events)),('behavior_occurrence',len(behaviors))]:
            assert get('/alerts/counts',{'source':source,'chip':'all','include_hidden':True})['all']==total
        if events:
            event=events[0]
            detail=get('/events/'+str(event.event_id))
            assert detail['canonical_track_id']==event.canonical_track_id
            assert detail['handling_status']==event.handling_status and detail['revision']==event.revision
            get('/events/'+str(event.event_id)+'/handling-transitions')
            get('/events/'+str(event.event_id)+'/deliveries')
        if behaviors:
            occurrence=behaviors[0]
            detail=get('/behavior-occurrences/'+str(occurrence.occurrence_id))
            assert detail['camera_session_id']==str(occurrence.camera_session_id)
            get('/behavior-occurrences/'+str(occurrence.occurrence_id)+'/handling-transitions')
            get('/behavior-occurrences/'+str(occurrence.occurrence_id)+'/deliveries')
    elapsed=perf_counter()-start
    scope=filtered_scope(AlertFilters(chip='all',include_hidden=True))
    query=select(scope).order_by(scope.c.started_at.desc(),scope.c.subject_type.asc(),scope.c.subject_id.desc()).limit(51)
    with engine.connect() as connection:
        connection.execute(text("SET TIME ZONE 'UTC'"))
        plan=connection.execute(text('EXPLAIN (ANALYZE,BUFFERS,FORMAT JSON) '+str(query.compile(
            dialect=engine.dialect,compile_kwargs={'literal_binds':True})))).scalar_one()
        assert fingerprint(connection,columns)[1]==original,'Read-only API calls changed cloned data'
    engine.dispose()
    assert state()==source_state,'Source service inventory changed'
    receipt={'status':'passed','checked_at':datetime.now(UTC).isoformat(),'clone_database':database,
             'base_clone_database':BASE,'security_events':len(events),'behavior_occurrences':len(behaviors),
             'all_alerts':counts['all'],'visible_alerts':visible,'pages_read':pages,'api_requests':requests,
             'api_seconds':elapsed,'feed_execution_ms':plan[0]['Execution Time'],
             'feed_planning_ms':plan[0]['Planning Time'],'original_table_fingerprints':original,
             'read_only_api_data_preserved':True,'source_services_unchanged':True,'external_messages_sent':0,
             'media_files_not_copied':True,'authentication':'temporary test signing key on isolated ASGI app'}
    (directory/'result.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
    (directory/'feed-explain.json').write_text(json.dumps(plan,indent=2)+'\n',encoding='utf-8')
    print('PASS IA4 read-only API clone: '+str(directory/'result.json'))
    print(f'Alerts {counts["all"]}, pages {pages}, API seconds {elapsed:.3f}, feed ms {plan[0]["Execution Time"]:.3f}')


if __name__=='__main__':
    main()
