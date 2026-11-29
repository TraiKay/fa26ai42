from uuid import uuid4

from sqlalchemy import select

from fa26ai42_backend.models import AlertChannel, AlertDelivery, BehaviorHandlingTransition, User
from tests.integration.test_dashboard_api import FakeEventUpdateBroker, create_operator, login
from tests.integration.test_delivery_v3 import behavior
from tests.integration.test_event_ingestion import seed_contract_references


def test_behavior_audit_and_deliveries_are_read_only_and_subject_scoped(client,session_factory):
    seed_contract_references(session_factory)
    client.app.state.event_update_broker=FakeEventUpdateBroker()
    create_operator(session_factory)
    headers=login(client,'operator')
    key,identifier=behavior(session_factory)
    other_key,other=behavior(session_factory)
    url=f'/api/v1/behavior-occurrences/{identifier}'
    for suffix in ('handling-transitions','deliveries'):
        response=client.get(url+'/'+suffix)
        assert response.status_code==401
    assert client.get(url+'/handling-transitions',headers=headers).json()==[]
    assert client.get(url+'/deliveries',headers=headers).json()=={'items':[],'next_cursor':None}
    response=client.patch(url+'/handling',headers=headers,json={'handling_status':'false_alarm','note':'Chỉ lượt này'})
    assert response.status_code==200
    audit=client.get(url+'/handling-transitions',headers=headers).json()
    assert len(audit)==1 and audit[0]['from_status']=='new' and audit[0]['to_status']=='false_alarm'
    with session_factory.begin() as session:
        actor=session.scalar(select(User).where(User.username=='operator'))
        assert audit[0]['handled_by_user_public_id']==str(actor.public_id)
        for index in range(2):
            channel=AlertChannel(name=f'History {index}',channel_type='dashboard')
            session.add(channel)
            session.flush()
            session.add(AlertDelivery(channel_id=channel.id,behavior_occurrence_id=key,status='uncertain'))
        assert session.scalar(select(BehaviorHandlingTransition)).note=='Chỉ lượt này'
    page=client.get(url+'/deliveries',headers=headers,params={'limit':1}).json()
    assert len(page['items'])==1 and page['next_cursor']
    row=page['items'][0]
    assert row['occurrence_id']==str(identifier) and row['event_id'] is None and row['subject_type']=='behavior_occurrence'
    assert row['status']=='uncertain' and row['channel_type']=='dashboard'
    next_page=client.get(url+'/deliveries',headers=headers,params={'limit':1,'cursor':page['next_cursor']}).json()
    assert len(next_page['items'])==1 and next_page['next_cursor'] is None
    assert next_page['items'][0]['delivery_ref']!=row['delivery_ref']
    assert client.get(f'/api/v1/behavior-occurrences/{other}/handling-transitions',headers=headers).json()==[]
    wrong=client.get(f'/api/v1/behavior-occurrences/{other}/deliveries',headers=headers,params={'cursor':page['next_cursor']})
    assert wrong.status_code==409
    missing=client.get(f'/api/v1/behavior-occurrences/{uuid4()}/handling-transitions',headers=headers)
    assert missing.status_code==404
