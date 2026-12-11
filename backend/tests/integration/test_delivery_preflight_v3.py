from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from fa26ai42_backend.alert_config import load_alert_policy
from fa26ai42_backend.alert_deliveries import DeliveryClaim, DeliveryWorker, SendDelay, SendResult
from fa26ai42_backend.alert_dispatch import AlertDispatcher
from fa26ai42_backend.alert_transports import AlertMessage, send_telegram
from fa26ai42_backend.models import AlertDelivery
from tests.integration.test_delivery_v3 import queue_external, state


@pytest.mark.parametrize('failure',['quota','database'])
def test_known_preflight_failure_retries_without_claiming_unknown_send(session_factory,app_settings,failure):
    key=queue_external(session_factory)
    now=datetime.now(UTC)
    policy=load_alert_policy()
    def unavailable(*_):
        raise RedisConnectionError('private details must not be logged')
    def database_unavailable():
        raise SQLAlchemyError('known preflight database outage')
    dispatcher=AlertDispatcher(database_unavailable if failure=='database' else session_factory,
                               SimpleNamespace(eval=unavailable),app_settings,policy)
    worker=DeliveryWorker(session_factory,policy,lambda:now)
    assert worker.run_once(dispatcher.send)
    assert state(session_factory,key)[:3]==('pending',1,now+timedelta(seconds=5))


@pytest.mark.parametrize('outcome',[SendDelay(5,attempted=False),SendResult.TEMPORARY_FAILURE])
def test_late_authoritative_no_send_can_resolve_same_attempt_uncertainty(session_factory,outcome):
    key=queue_external(session_factory)
    now=datetime.now(UTC)
    with session_factory.begin() as session:
        row=session.get(AlertDelivery,key)
        row.status='uncertain'
        row.attempt_count=1
        row.next_attempt_at=None
        channel=row.channel_id
    worker=DeliveryWorker(session_factory,load_alert_policy(),lambda:now)
    worker._complete(DeliveryClaim(key,None,channel,1),outcome)
    expected=('rate_limited',0) if isinstance(outcome,SendDelay) else ('pending',1)
    assert state(session_factory,key)[:3]==(*expected,now+timedelta(seconds=5))


@pytest.mark.parametrize('body',[b'',b'{}',b'<html>unknown server error</html>'])
def test_telegram_server_error_without_explicit_rejection_stays_uncertain(monkeypatch,body):
    connection=MagicMock()
    connection.return_value.getresponse.return_value.status=503
    connection.return_value.getresponse.return_value.read.return_value=body
    monkeypatch.setattr('fa26ai42_backend.alert_transports.HTTPSConnection',connection)
    assert send_telegram('42:example','-123',AlertMessage('test',None),10)==SendResult.UNCERTAIN


def test_telegram_explicit_server_rejection_is_safe_to_retry(monkeypatch):
    connection=MagicMock()
    connection.return_value.getresponse.return_value.status=503
    connection.return_value.getresponse.return_value.read.return_value=b'{"ok":false,"error_code":503}'
    monkeypatch.setattr('fa26ai42_backend.alert_transports.HTTPSConnection',connection)
    assert send_telegram('42:example','-123',AlertMessage('test',None),10)==SendResult.TEMPORARY_FAILURE
