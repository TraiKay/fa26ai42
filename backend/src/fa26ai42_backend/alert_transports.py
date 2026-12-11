import json
import re
import ssl
from contextlib import closing
from dataclasses import dataclass
from email.errors import HeaderParseError
from email.headerregistry import Address
from email.message import EmailMessage
from http.client import HTTPException, HTTPSConnection
from smtplib import SMTPException, SMTPRecipientsRefused, SMTPResponseException, SMTPServerDisconnected, SMTP_SSL
from uuid import uuid4

from fa26ai42_backend.alert_deliveries import SendDelay, SendResult


@dataclass(frozen=True, slots=True)
class AlertMessage:
    text: str
    jpeg: bytes | None

    @property
    def success(self) -> SendResult:
        return SendResult.SENT_WITHOUT_SNAPSHOT if self.jpeg is None else SendResult.SENT


def _telegram_request(chat_id: str, message: AlertMessage) -> tuple[str, str, bytes]:
    if message.jpeg is None:
        body = json.dumps({"chat_id": chat_id, "text": message.text}).encode("utf-8")
        return "sendMessage", "application/json", body

    boundary = uuid4().hex
    fields = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode("utf-8")
        for name, value in (("chat_id", chat_id), ("caption", message.text))
    ]
    photo_header = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="photo"; filename="snapshot.jpg"\r\n'
        "Content-Type: image/jpeg\r\n\r\n"
    ).encode("ascii")
    body = b"".join([*fields, photo_header, message.jpeg, f"\r\n--{boundary}--\r\n".encode("ascii")])
    return "sendPhoto", f"multipart/form-data; boundary={boundary}", body


def _telegram_payload(body: bytes) -> dict:
    try:
        payload = json.loads(body)
    except (ValueError, UnicodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _telegram_delay(payload: dict) -> SendDelay | SendResult:
    parameters = payload.get("parameters")
    if isinstance(parameters, dict):
        delay = parameters.get("retry_after")
        if type(delay) is int and 0 < delay <= 2**31 - 1:
            return SendDelay(delay, attempted=True)
    return SendResult.RATE_LIMITED


def send_telegram(token: str, chat_id: str, message: AlertMessage, timeout: float) -> SendResult | SendDelay:
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token) or not re.fullmatch(r"-?[0-9]+|@[A-Za-z0-9_]+", chat_id):
        return SendResult.PERMANENT_FAILURE
    method, content_type, body = _telegram_request(chat_id, message)
    attempted = confirmed = False
    try:
        with closing(HTTPSConnection("api.telegram.org", timeout=timeout)) as connection:
            connection.connect()
            attempted = True
            connection.request("POST", f"/bot{token}/{method}", body=body, headers={"Content-Type": content_type})
            response = connection.getresponse()
            status = response.status
            payload = _telegram_payload(response.read(16_384)) if status in (200, 429) or status >= 500 else {}
            confirmed = status == 200 and payload.get("ok") is True
    except (HTTPException, OSError):
        if confirmed:
            return message.success
        return SendResult.UNCERTAIN if attempted else SendResult.TEMPORARY_FAILURE
    if status == 429 or payload.get("error_code") == 429:
        return _telegram_delay(payload)
    if status >= 500:
        return SendResult.TEMPORARY_FAILURE if payload.get("ok") is False else SendResult.UNCERTAIN
    if status != 200 or payload.get("ok") is False:
        return SendResult.PERMANENT_FAILURE
    return message.success if payload.get("ok") is True else SendResult.UNCERTAIN


def _smtp_failure(code: int) -> SendResult:
    return SendResult.TEMPORARY_FAILURE if 400 <= code < 500 else SendResult.PERMANENT_FAILURE


def send_gmail(sender: str, recipient: str, password: str, message: AlertMessage, timeout: float) -> SendResult:
    if not password:
        return SendResult.PERMANENT_FAILURE
    try:
        from_address = Address(addr_spec=sender)
        to_address = Address(addr_spec=recipient)
    except (ValueError, HeaderParseError, IndexError):
        return SendResult.PERMANENT_FAILURE

    email = EmailMessage()
    email["From"] = from_address
    email["To"] = to_address
    email["Subject"] = "Cảnh báo FA26AI42"
    email.set_content(message.text)
    if message.jpeg is not None:
        email.add_attachment(message.jpeg, maintype="image", subtype="jpeg", filename="snapshot.jpg")
    attempted = confirmed = False
    try:
        with closing(SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=timeout)) as server:
            server.login(from_address.addr_spec, password)
            attempted = True
            server.send_message(email, from_addr=from_address.addr_spec, to_addrs=[to_address.addr_spec])
            confirmed = True
    except SMTPRecipientsRefused as exc:
        code, _ = exc.recipients[to_address.addr_spec]
        return _smtp_failure(code)
    except SMTPResponseException as exc:
        return _smtp_failure(exc.smtp_code)
    except SMTPServerDisconnected:
        return message.success if confirmed else SendResult.UNCERTAIN if attempted else SendResult.TEMPORARY_FAILURE
    except SMTPException:
        return message.success if confirmed else SendResult.UNCERTAIN if attempted else SendResult.PERMANENT_FAILURE
    except OSError:
        return message.success if confirmed else SendResult.UNCERTAIN if attempted else SendResult.TEMPORARY_FAILURE
    return message.success
