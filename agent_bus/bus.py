from __future__ import annotations

import logging
import threading
from typing import Optional

from .models import MessageEnvelope
from .router import Handler, LocalRouter
from .transport import InProcessTransport, Transport

logger = logging.getLogger(__name__)


class MessageBus:
    """Ties a transport and router together; runs a background dispatch thread."""

    def __init__(self, transport: Optional[Transport] = None) -> None:
        self._transport = transport or InProcessTransport()
        self._router = LocalRouter()
        self._running = False
        self._thread: Optional[threading.Thread] = None

    def subscribe(self, name: str, handler: Handler) -> None:
        self._router.subscribe(name, handler)
        self._transport.register_target(name)

    def unsubscribe(self, name: str) -> None:
        self._router.unsubscribe(name)
        self._transport.unregister_target(name)

    def publish(self, envelope: MessageEnvelope) -> None:
        self._transport.send(envelope)

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._dispatch_loop, daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 2.0) -> None:
        self._running = False
        if self._thread:
            self._thread.join(timeout=timeout)
        self._transport.close()

    def _dispatch_loop(self) -> None:
        while self._running:
            envelope = self._transport.receive(timeout=0.1)
            if envelope is not None:
                self._router.route(envelope)

    def __enter__(self) -> "MessageBus":
        self.start()
        return self

    def __exit__(self, *_) -> None:
        self.stop()
