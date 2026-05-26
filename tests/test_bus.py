from __future__ import annotations

import threading
import time

import pytest

from agent_bus import MessageBus, MessageEnvelope
from agent_bus.transport import SQLiteTransport


def env(frm: str = "sender", to: str = "target", msg: str = "hello") -> MessageEnvelope:
    return MessageEnvelope(message_from=frm, message_to=to, message=msg)


# ---------------------------------------------------------------------------
# In-process bus (InProcessTransport default)
# ---------------------------------------------------------------------------


class TestMessageBusInProcess:
    def test_basic_publish_subscribe(self):
        received: list[MessageEnvelope] = []
        ready = threading.Event()

        def handler(e: MessageEnvelope) -> None:
            received.append(e)
            ready.set()

        with MessageBus() as bus:
            bus.subscribe("target", handler)
            bus.publish(env())
            assert ready.wait(timeout=1.0), "message not delivered within 1 s"

        assert len(received) == 1
        assert received[0].message_to == "target"

    def test_only_named_target_receives(self):
        inbox_a: list[MessageEnvelope] = []
        inbox_b: list[MessageEnvelope] = []
        ready = threading.Event()

        with MessageBus() as bus:
            bus.subscribe("agent-a", inbox_a.append)
            bus.subscribe("agent-b", lambda e: (inbox_b.append(e), ready.set()))
            bus.publish(env(to="agent-b", msg="for b"))
            assert ready.wait(timeout=1.0)
            time.sleep(0.15)  # let bus-a dispatch cycle run

        assert inbox_a == []
        assert len(inbox_b) == 1

    def test_unsubscribe_stops_delivery(self):
        received: list[MessageEnvelope] = []
        with MessageBus() as bus:
            bus.subscribe("target", received.append)
            bus.unsubscribe("target")
            bus.publish(env())
            time.sleep(0.3)  # several dispatch cycles

        assert received == []

    def test_messages_delivered_in_order(self):
        received: list[MessageEnvelope] = []
        ready = threading.Event()

        def handler(e: MessageEnvelope) -> None:
            received.append(e)
            if len(received) == 3:
                ready.set()

        with MessageBus() as bus:
            bus.subscribe("target", handler)
            for i in range(3):
                bus.publish(env(msg=str(i)))
            assert ready.wait(timeout=1.0)

        assert [e.message for e in received] == ["0", "1", "2"]

    def test_context_manager_stops_bus(self):
        bus = MessageBus()
        with bus:
            bus.subscribe("t", lambda e: None)
        assert not bus._running


# ---------------------------------------------------------------------------
# Cross-process bus: two MessageBus instances sharing a SQLite file
# ---------------------------------------------------------------------------


class TestMessageBusSQLiteCrossProcess:
    def test_cross_process_delivery(self, tmp_path):
        db = str(tmp_path / "bus.db")
        received: list[MessageEnvelope] = []
        ready = threading.Event()

        bus_pub = MessageBus(SQLiteTransport(db))
        bus_sub = MessageBus(SQLiteTransport(db))
        bus_sub.subscribe("reviewer", lambda e: (received.append(e), ready.set()))

        with bus_pub, bus_sub:
            bus_pub.publish(env(to="reviewer", msg="please review"))
            assert ready.wait(timeout=2.0), "cross-process message not delivered"

        assert len(received) == 1
        assert received[0].message_to == "reviewer"

    def test_exact_target_isolation_cross_process(self, tmp_path):
        db = str(tmp_path / "bus.db")
        inbox_a: list[MessageEnvelope] = []
        inbox_b: list[MessageEnvelope] = []
        ready = threading.Event()

        bus_pub = MessageBus(SQLiteTransport(db))
        bus_a = MessageBus(SQLiteTransport(db))
        bus_b = MessageBus(SQLiteTransport(db))

        bus_a.subscribe("agent-a", inbox_a.append)
        bus_b.subscribe("agent-b", lambda e: (inbox_b.append(e), ready.set()))

        with bus_pub, bus_a, bus_b:
            bus_pub.publish(env(to="agent-b", msg="for b only"))
            assert ready.wait(timeout=2.0)
            time.sleep(0.2)  # let bus_a dispatch cycle run

        assert inbox_a == []
        assert len(inbox_b) == 1

    def test_late_subscriber_receives_persisted_message(self, tmp_path):
        db = str(tmp_path / "bus.db")
        received: list[MessageEnvelope] = []
        ready = threading.Event()

        # Publish before subscriber exists
        bus_pub = MessageBus(SQLiteTransport(db))
        with bus_pub:
            bus_pub.publish(env(to="late-sub", msg="sent early"))

        # Subscriber starts after publisher has already stopped
        bus_sub = MessageBus(SQLiteTransport(db))
        bus_sub.subscribe("late-sub", lambda e: (received.append(e), ready.set()))
        with bus_sub:
            assert ready.wait(timeout=2.0), "persisted message not delivered to late subscriber"

        assert len(received) == 1
        assert received[0].message == "sent early"

    def test_publisher_and_subscriber_same_bus(self, tmp_path):
        db = str(tmp_path / "bus.db")
        received: list[MessageEnvelope] = []
        ready = threading.Event()

        bus = MessageBus(SQLiteTransport(db))
        bus.subscribe("agent", lambda e: (received.append(e), ready.set()))
        with bus:
            bus.publish(env(to="agent", msg="loopback"))
            assert ready.wait(timeout=1.0)

        assert len(received) == 1

    def test_no_message_loss_with_multiple_messages(self, tmp_path):
        db = str(tmp_path / "bus.db")
        received: list[MessageEnvelope] = []
        ready = threading.Event()
        count = 5

        def handler(e: MessageEnvelope) -> None:
            received.append(e)
            if len(received) == count:
                ready.set()

        bus_pub = MessageBus(SQLiteTransport(db))
        bus_sub = MessageBus(SQLiteTransport(db))
        bus_sub.subscribe("consumer", handler)

        with bus_pub, bus_sub:
            for i in range(count):
                bus_pub.publish(env(to="consumer", msg=str(i)))
            assert ready.wait(timeout=3.0), f"only got {len(received)}/{count} messages"

        assert len(received) == count
        assert [e.message for e in received] == [str(i) for i in range(count)]
