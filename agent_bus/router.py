from __future__ import annotations

import logging
from typing import Callable

from .models import MessageEnvelope

logger = logging.getLogger(__name__)

Handler = Callable[[MessageEnvelope], None]


class LocalRouter:
    def __init__(self) -> None:
        self._subscribers: dict[str, Handler] = {}

    def subscribe(self, name: str, handler: Handler) -> None:
        self._subscribers[name] = handler

    def unsubscribe(self, name: str) -> None:
        self._subscribers.pop(name, None)

    def route(self, envelope: MessageEnvelope) -> bool:
        handler = self._subscribers.get(envelope.message_to)
        if handler is None:
            logger.info(
                "no subscriber for target=%s from=%s",
                envelope.message_to,
                envelope.message_from,
            )
            return False
        logger.info(
            "delivering from=%s to=%s",
            envelope.message_from,
            envelope.message_to,
        )
        handler(envelope)
        return True
