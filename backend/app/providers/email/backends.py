"""Outbound email adapters. Removal requests and notifications both go through these."""

from __future__ import annotations

import logging
import smtplib
import ssl
import uuid
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.utils import make_msgid

from app.core.errors import ProviderError

logger = logging.getLogger("privacyguard.email")


@dataclass
class OutgoingEmail:
    to: str
    subject: str
    body: str
    reply_to: str | None = None
    cc: list[str] = field(default_factory=list)
    headers: dict[str, str] = field(default_factory=dict)


@dataclass
class SendResult:
    message_id: str
    accepted: bool
    provider: str


class EmailBackend:
    name = "base"

    def send(self, msg: OutgoingEmail) -> SendResult:
        raise NotImplementedError


class MemoryEmailBackend(EmailBackend):
    """Test backend; set `fail_next` to simulate a delivery failure."""

    name = "memory"

    def __init__(self):
        self.outbox: list[OutgoingEmail] = []
        self.fail_next = False

    def send(self, msg):
        if self.fail_next:
            self.fail_next = False
            raise ProviderError("SMTP server refused the message", code="email_send_failed")
        self.outbox.append(msg)
        return SendResult(message_id=f"<{uuid.uuid4()}@memory>", accepted=True, provider=self.name)


class ConsoleEmailBackend(MemoryEmailBackend):
    """Development backend: keeps messages in memory and logs only metadata (no bodies, no addresses)."""

    name = "console"

    def send(self, msg):
        res = super().send(msg)
        logger.info("email captured (dev)", extra={"extra_fields": {"subject_len": len(msg.subject), "id": res.message_id}})
        return res


class SmtpEmailBackend(EmailBackend):
    name = "smtp"

    def __init__(self, host, port, username, password, starttls, mail_from):
        self.host, self.port, self.username, self.password = host, port, username, password
        self.starttls, self.mail_from = starttls, mail_from

    def send(self, msg):
        em = EmailMessage()
        em["From"] = self.mail_from
        em["To"] = msg.to
        if msg.cc:
            em["Cc"] = ", ".join(msg.cc)
        if msg.reply_to:
            em["Reply-To"] = msg.reply_to
        em["Subject"] = msg.subject
        mid = make_msgid(domain=self.mail_from.split("@")[-1].strip(">"))
        em["Message-ID"] = mid
        for k, v in msg.headers.items():
            em[k] = v
        em.set_content(msg.body)
        try:
            with smtplib.SMTP(self.host, self.port, timeout=20) as s:
                if self.starttls:
                    s.starttls(context=ssl.create_default_context())
                if self.username:
                    s.login(self.username, self.password or "")
                refused = s.send_message(em)
        except (smtplib.SMTPException, OSError) as exc:
            raise ProviderError("Email could not be sent", code="email_send_failed") from exc
        if refused:
            raise ProviderError("Recipient refused by mail server", code="email_send_failed")
        return SendResult(message_id=mid, accepted=True, provider=self.name)
