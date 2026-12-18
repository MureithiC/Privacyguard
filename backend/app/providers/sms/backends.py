"""SMS adapters for phone verification. Production: implement a Twilio/Vonage adapter with this interface."""

from __future__ import annotations

import logging

logger = logging.getLogger("privacyguard.sms")


class MemorySmsBackend:
    name = "memory"

    def __init__(self):
        self.outbox: list[tuple[str, str]] = []

    def send(self, to_e164: str, text: str) -> None:
        self.outbox.append((to_e164, text))


class ConsoleSmsBackend(MemorySmsBackend):
    name = "console"

    def send(self, to_e164, text):
        super().send(to_e164, text)
        logger.info("sms captured (dev)")
