from datetime import UTC, datetime
from http.client import HTTPException
from smtplib import SMTPServerDisconnected
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from pydantic import ValidationError

from fa26ai42_backend.alert_deliveries import SendResult
from fa26ai42_backend.alert_transports import AlertMessage, send_gmail, send_telegram
from fa26ai42_backend.api.alert_channels import delivery_response
from fa26ai42_backend.models import AlertDelivery
from fa26ai42_backend.settings import Settings


def settings(**values):
    return Settings(_env_file=None,jwt_secret='test-jwt-secret-long-enough-for-validation',**values)


@pytest.mark.parametrize('origin',['https://example.test/app','https://user:pass@example.test',
                                  'https://example.test?x=1','https://example.test#fragment',
                                  'ftp://example.test','https://example.test/../','https://example.test\n',
                                  'https://example.test:bad','http://[invalid'])
def test_public_dashboard_origin_rejects_paths_credentials_or_controls(origin):
    with pytest.raises(ValidationError):
        settings(dashboard_public_base_url=origin)


def test_public_dashboard_origin_accepts_empty_or_http_origin():
    assert settings().dashboard_public_base_url==''
    assert settings(dashboard_public_base_url='http://127.0.0.1:60381/').dashboard_public_base_url=='http://127.0.0.1:60381'


@pytest.mark.parametrize('stage',['request','getresponse','read'])
def test_telegram_unknown_outcome_after_request_is_not_retried(monkeypatch,stage):
    https=MagicMock()
    connection=https.return_value
    connection.getresponse.return_value.status=200
    if stage=='read':
        connection.getresponse.return_value.read.side_effect=TimeoutError('private provider detail')
    else:
        getattr(connection,stage).side_effect=HTTPException('private provider detail')
    monkeypatch.setattr('fa26ai42_backend.alert_transports.HTTPSConnection',https)
    assert send_telegram('42:example','-123',AlertMessage('test',None),10)==SendResult.UNCERTAIN


def test_telegram_connect_failure_is_safe_to_retry(monkeypatch):
    https=MagicMock()
    https.return_value.getresponse.return_value.status=200
    https.return_value.getresponse.return_value.read.return_value=b'{"ok":true}'
    https.return_value.connect.side_effect=TimeoutError('before send')
    monkeypatch.setattr('fa26ai42_backend.alert_transports.HTTPSConnection',https)
    assert send_telegram('42:example','-123',AlertMessage('test',None),10)==SendResult.TEMPORARY_FAILURE
    https.return_value.request.assert_not_called()


def test_smtp_unknown_send_outcome_is_uncertain_but_login_failure_is_retryable(monkeypatch):
    smtp=MagicMock()
    smtp.return_value.send_message.side_effect=SMTPServerDisconnected('after DATA possibly accepted')
    monkeypatch.setattr('fa26ai42_backend.alert_transports.SMTP_SSL',smtp)
    assert send_gmail('from@example.test','to@example.test','example-only',AlertMessage('test',None),10)==SendResult.UNCERTAIN
    smtp.return_value.send_message.side_effect=None
    smtp.return_value.login.side_effect=TimeoutError('before DATA')
    assert send_gmail('from@example.test','to@example.test','example-only',AlertMessage('test',None),10)==SendResult.TEMPORARY_FAILURE


def test_behavior_delivery_is_not_test_send_and_keeps_stable_reference():
    channel=uuid4()
    occurrence=uuid4()
    row=AlertDelivery(id=17,channel_id=1,status='uncertain',attempt_count=1,created_at=datetime.now(UTC),
                      last_error_code='delivery_outcome_uncertain')
    response=delivery_response(row,channel,None,occurrence)
    assert response.subject_type=='behavior_occurrence' and response.occurrence_id==occurrence
    assert response.event_id is None and response.last_error_code=='delivery_outcome_uncertain'
    assert delivery_response(row,channel,None).subject_type=='test'
    assert delivery_response(row,channel,None).delivery_ref==response.delivery_ref


def test_confirmed_provider_success_is_not_lost_when_connection_close_fails(monkeypatch):
    https=MagicMock()
    https.return_value.getresponse.return_value.status=200
    https.return_value.getresponse.return_value.read.return_value=b'{"ok":true}'
    https.return_value.close.side_effect=OSError('close failed after provider confirmed')
    monkeypatch.setattr('fa26ai42_backend.alert_transports.HTTPSConnection',https)
    message=AlertMessage('test',None)
    assert send_telegram('42:example','-123',message,10)==message.success
