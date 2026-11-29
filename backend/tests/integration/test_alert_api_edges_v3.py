from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from fa26ai42_backend.api.event_groups import cursor_encode
from fa26ai42_backend.delivery_history import list_subject_deliveries
from fa26ai42_backend.event_realtime import EventUpdatePublishError
from fa26ai42_backend.models import Camera
from tests.integration.test_alert_feed_v3 import behavior, security
from tests.integration.test_dashboard_api import login
from tests.integration.test_event_ingestion import seed_contract_references


def test_today_cursor_is_bound_to_day_and_valid_source_kind(client,session_factory,monkeypatch):
    from fa26ai42_backend.api import alerts
    seed_contract_references(session_factory)
    headers=login(client,'admin')
    fixed=datetime(2026,11,29,12,tzinfo=UTC)
    monkeypatch.setattr(alerts,'day_bounds',lambda _:(fixed-timedelta(hours=1),fixed+timedelta(hours=1)))
    security(session_factory,at=fixed-timedelta(seconds=2))
    security(session_factory,at=fixed-timedelta(seconds=1))
    params={'chip':'today','source':'security_event','kind':'intrusion','limit':1}
    first=client.get('/api/v1/alerts',headers=headers,params=params).json()
    assert first['next_cursor'] and len(first['items'])==1
    second=client.get('/api/v1/alerts',headers=headers,params={**params,'cursor':first['next_cursor']})
    assert second.status_code==200 and len(second.json()['items'])==1
    fixed+=timedelta(days=1)
    response=client.get('/api/v1/alerts',headers=headers,params={**params,'cursor':first['next_cursor']})
    assert response.status_code==409


def test_legacy_behavior_pagination_filters_and_publish_failure_preserve_commit(client,session_factory):
    from fa26ai42_backend.api.behaviors import load_behavior_response
    seed_contract_references(session_factory)
    headers=login(client,'admin')
    base=datetime.now(UTC)-timedelta(minutes=1)
    first=behavior(session_factory,at=base)
    behavior(session_factory,at=base+timedelta(seconds=1))
    with session_factory() as session:
        camera=session.scalar(select(Camera.public_id))
        assert load_behavior_response(session,uuid4()) is None
    params={'camera_id':str(camera),'kind':'long_presence','from_time':base.isoformat(),
            'to_time':(base+timedelta(seconds=2)).isoformat(),'limit':1}
    page=client.get('/api/v1/behavior-occurrences',headers=headers,params=params).json()
    assert page['next_cursor']
    other=client.get('/api/v1/behavior-occurrences',headers=headers,params={**params,'cursor':page['next_cursor']})
    assert other.status_code==200 and len(other.json()['items'])==1 and other.json()['next_cursor'] is None
    for bad in ({'from_time':'2026-11-29T12:00:00'},
                {'from_time':base.isoformat(),'to_time':(base-timedelta(seconds=1)).isoformat()}):
        response=client.get('/api/v1/behavior-occurrences',headers=headers,params=bad)
        assert response.status_code==422
    class FailingBehaviorBroker:
        def publish_behavior(self,_):
            raise EventUpdatePublishError('test outage')
    client.app.state.event_update_broker=FailingBehaviorBroker()
    response=client.patch(f'/api/v1/behavior-occurrences/{first}/handling',headers=headers,json={'handling_status':'acknowledged'})
    assert response.status_code==200 and response.json()['handling_status']=='acknowledged'


@pytest.mark.parametrize('after',[None,[],['bad-time',str(uuid4())],
                                  ['2026-11-29T12:00:00',str(uuid4())],
                                  ['2026-11-29T12:00:00Z','invalid-uuid']])
def test_subject_delivery_history_rejects_malformed_signed_cursor(client,session_factory,after):
    from uuid import UUID
    seed_contract_references(session_factory)
    identifier=UUID(behavior(session_factory))
    request=SimpleNamespace(app=client.app)
    cursor=cursor_encode(request,{'scope':'behavior-deliveries:'+str(identifier),'after':after})
    with session_factory() as session:
        with pytest.raises(HTTPException) as error:
            list_subject_deliveries(request,session,occurrence_id=identifier,cursor=cursor)
        assert error.value.status_code==409
        with pytest.raises(ValueError,match='Exactly one'):
            list_subject_deliveries(request,session)
