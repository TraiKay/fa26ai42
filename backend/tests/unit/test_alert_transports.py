import json
from email import policy
from email.parser import BytesParser
from http.client import HTTPException
from smtplib import SMTPException, SMTPRecipientsRefused, SMTPResponseException, SMTPServerDisconnected
from unittest.mock import MagicMock

import pytest

from fa26ai42_backend.alert_deliveries import SendDelay, SendResult
from fa26ai42_backend.alert_transports import AlertMessage, send_gmail, send_telegram


@pytest.mark.parametrize("image", [None, b"test-image"])
def test_telegram_uses_fixed_host_and_plain_text_or_photo(monkeypatch, image):
    https = MagicMock()
    connection = https.return_value
    response = connection.getresponse.return_value
    response.status = 200
    response.read.return_value = b'{"ok":true}'
    monkeypatch.setattr("fa26ai42_backend.alert_transports.HTTPSConnection", https)
    result = send_telegram("42:example", "-123", AlertMessage("Cảnh báo <mẫu>", image), 10)
    assert result == (SendResult.SENT_WITHOUT_SNAPSHOT if image is None else SendResult.SENT)
    assert https.call_args.args == ("api.telegram.org",)
    method, path = connection.request.call_args.args
    assert method == "POST"
    body = connection.request.call_args.kwargs["body"]
    if image is None:
        assert path == "/bot42:example/sendMessage"
        assert json.loads(body) == {"chat_id": "-123", "text": "Cảnh báo <mẫu>"}
    else:
        assert path == "/bot42:example/sendPhoto"
        content_type = connection.request.call_args.kwargs["headers"]["Content-Type"]
        multipart = BytesParser(policy=policy.default).parsebytes(
            b"Content-Type: " + content_type.encode("ascii") + b"\r\n\r\n" + body
        )
        parts = {part.get_param("name", header="content-disposition"): part.get_payload(decode=True)
                 for part in multipart.iter_parts()}
        assert parts == {"chat_id": b"-123", "caption": "Cảnh báo <mẫu>".encode(), "photo": image}
    connection.close.assert_called_once()


def test_telegram_honors_provider_retry_after(monkeypatch):
    https = MagicMock()
    response = https.return_value.getresponse.return_value
    response.status = 429
    response.read.return_value = b'{"ok":false,"parameters":{"retry_after":90}}'
    monkeypatch.setattr("fa26ai42_backend.alert_transports.HTTPSConnection", https)
    assert send_telegram("42:example", "-123", AlertMessage("Mẫu", None), 10) == SendDelay(90, attempted=True)


@pytest.mark.parametrize("image", [None, b"test-image"])
def test_gmail_tls_sends_single_recipient_and_optional_jpeg(monkeypatch, image):
    smtp = MagicMock()
    monkeypatch.setattr("fa26ai42_backend.alert_transports.SMTP_SSL", smtp)
    assert send_gmail("sender@example.test", "receiver@example.test", "example-only",
                      AlertMessage("Cảnh báo mẫu", image), 10) == (
        SendResult.SENT_WITHOUT_SNAPSHOT if image is None else SendResult.SENT
    )
    assert smtp.call_args.args == ("smtp.gmail.com", 465)
    assert smtp.call_args.kwargs["context"].check_hostname
    server = smtp.return_value
    server.login.assert_called_once_with("sender@example.test", "example-only")
    message = server.send_message.call_args.args[0]
    assert message["To"] == "receiver@example.test"
    assert message.get_body().get_content().strip() == "Cảnh báo mẫu"
    assert [item.get_payload(decode=True) for item in message.iter_attachments()] == (
        [] if image is None else [image]
    )
    server.close.assert_called_once()


@pytest.mark.parametrize(("status", "body", "expected"), [
    (503, b"", SendResult.UNCERTAIN),
    (403, b"", SendResult.PERMANENT_FAILURE),
    (302, b"", SendResult.PERMANENT_FAILURE),
    (429, b"[]", SendResult.RATE_LIMITED),
    (429, b'{"parameters":{"retry_after":true}}', SendResult.RATE_LIMITED),
    (429, b'{"parameters":{"retry_after":0}}', SendResult.RATE_LIMITED),
    (429, b'{"parameters":{"retry_after":2147483648}}', SendResult.RATE_LIMITED),
    (200, b'{"ok":false,"error_code":400}', SendResult.PERMANENT_FAILURE),
    (200, b'{"ok":false,"error_code":429}', SendResult.RATE_LIMITED),
    (200, b"<html>", SendResult.UNCERTAIN),
])
def test_telegram_classifies_responses_without_logging_provider_data(monkeypatch, status, body, expected):
    https = MagicMock()
    response = https.return_value.getresponse.return_value
    response.status = status
    response.read.return_value = body
    monkeypatch.setattr("fa26ai42_backend.alert_transports.HTTPSConnection", https)
    assert send_telegram("42:example", "@example", AlertMessage("Mẫu", None), 10) == expected
    assert https.return_value.request.call_count == 1


@pytest.mark.parametrize(("token", "chat_id"), [("42:a/b", "-123"), ("42:example", "123\r\n")])
def test_telegram_rejects_bad_destination_or_token(monkeypatch, token, chat_id):
    https = MagicMock()
    monkeypatch.setattr("fa26ai42_backend.alert_transports.HTTPSConnection", https)
    assert send_telegram(token, chat_id, AlertMessage("Mẫu", None), 10) == SendResult.PERMANENT_FAILURE
    https.assert_not_called()


def test_telegram_network_failure_retries(monkeypatch):
    https = MagicMock(side_effect=HTTPException("fake provider error"))
    monkeypatch.setattr("fa26ai42_backend.alert_transports.HTTPSConnection", https)
    assert send_telegram("42:example", "-123", AlertMessage("Mẫu", None), 10) == SendResult.TEMPORARY_FAILURE


@pytest.mark.parametrize(("error", "expected"), [
    (SMTPRecipientsRefused({"receiver@example.test": (450, b"dummy")}), SendResult.TEMPORARY_FAILURE),
    (SMTPResponseException(550, b"dummy"), SendResult.PERMANENT_FAILURE),
    (SMTPServerDisconnected("dummy"), SendResult.UNCERTAIN),
    (SMTPException("dummy"), SendResult.UNCERTAIN),
    (TimeoutError("dummy"), SendResult.UNCERTAIN),
])
def test_gmail_classifies_errors_without_logging_provider_data(monkeypatch, error, expected):
    smtp = MagicMock()
    smtp.return_value.send_message.side_effect = error
    monkeypatch.setattr("fa26ai42_backend.alert_transports.SMTP_SSL", smtp)
    assert send_gmail("sender@example.test", "receiver@example.test", "example-only",
                      AlertMessage("Mẫu", None), 10) == expected
    smtp.return_value.close.assert_called_once()


@pytest.mark.parametrize(("sender", "recipient", "password"), [
    ("sender@example.test", "receiver@example.test", ""),
    ("", "receiver@example.test", "example-only"),
    ("sender@example.test", "local-only", "example-only"),
    ("sender@example.test", "two@example.test,extra@example.test", "example-only"),
    ("sender@example.test", "receiver@example.test\nBcc:extra@example.test", "example-only"),
])
def test_gmail_rejects_invalid_credentials_or_multiple_recipients(monkeypatch, sender, recipient, password):
    smtp = MagicMock()
    monkeypatch.setattr("fa26ai42_backend.alert_transports.SMTP_SSL", smtp)
    assert send_gmail(sender, recipient, password, AlertMessage("Mẫu", None), 10) == SendResult.PERMANENT_FAILURE
    smtp.assert_not_called()
