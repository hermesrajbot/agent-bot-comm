from __future__ import annotations

import pytest

from agent_bus import MessageEnvelope
from agent_bus.transport import InProcessTransport, SQLiteTransport


def env(frm: str = "a", to: str = "b", msg: str = "hello") -> MessageEnvelope:
    return MessageEnvelope(message_from=frm, message_to=to, message=msg)


# ---------------------------------------------------------------------------
# InProcessTransport
# ---------------------------------------------------------------------------


class TestInProcessTransport:
    def test_send_receive_roundtrip(self):
        t = InProcessTransport()
        e = env()
        t.send(e)
        assert t.receive(timeout=0.5) == e

    def test_receive_returns_none_when_empty(self):
        t = InProcessTransport()
        assert t.receive(timeout=0.02) is None

    def test_fifo_order(self):
        t = InProcessTransport()
        envs = [env(msg=str(i)) for i in range(5)]
        for e in envs:
            t.send(e)
        received = [t.receive(timeout=0.1) for _ in range(5)]
        assert received == envs

    def test_register_unregister_are_noops(self):
        t = InProcessTransport()
        t.register_target("x")
        t.unregister_target("x")
        e = env()
        t.send(e)
        assert t.receive(timeout=0.1) == e


# ---------------------------------------------------------------------------
# SQLiteTransport
# ---------------------------------------------------------------------------


class TestSQLiteTransport:
    def test_send_receive_roundtrip(self, tmp_path):
        t = SQLiteTransport(str(tmp_path / "bus.db"))
        t.register_target("b")
        e = env()
        t.send(e)
        result = t.receive(timeout=0.1)
        assert result is not None
        assert result.message_from == e.message_from
        assert result.message_to == e.message_to
        assert result.message == e.message

    def test_receive_returns_none_when_empty(self, tmp_path):
        t = SQLiteTransport(str(tmp_path / "bus.db"))
        t.register_target("b")
        assert t.receive(timeout=0.02) is None

    def test_receive_returns_none_without_targets(self, tmp_path):
        t = SQLiteTransport(str(tmp_path / "bus.db"))
        t.send(env())
        assert t.receive(timeout=0.02) is None

    def test_target_filtering_cross_instance(self, tmp_path):
        db = str(tmp_path / "bus.db")
        sender = SQLiteTransport(db)
        recv_a = SQLiteTransport(db)
        recv_b = SQLiteTransport(db)

        recv_a.register_target("agent-a")
        recv_b.register_target("agent-b")

        sender.send(env(to="agent-b"))

        assert recv_a.receive(timeout=0.02) is None
        result = recv_b.receive(timeout=0.1)
        assert result is not None
        assert result.message_to == "agent-b"

    def test_delivered_not_redelivered(self, tmp_path):
        t = SQLiteTransport(str(tmp_path / "bus.db"))
        t.register_target("b")
        t.send(env())
        assert t.receive(timeout=0.1) is not None
        assert t.receive(timeout=0.02) is None

    def test_unregister_stops_delivery(self, tmp_path):
        t = SQLiteTransport(str(tmp_path / "bus.db"))
        t.register_target("b")
        t.unregister_target("b")
        t.send(env())
        assert t.receive(timeout=0.02) is None

    def test_purge_delivered(self, tmp_path):
        t = SQLiteTransport(str(tmp_path / "bus.db"))
        t.register_target("b")
        for _ in range(3):
            t.send(env())
            t.receive(timeout=0.1)
        assert t.purge_delivered() == 3
        assert t.purge_delivered() == 0

    def test_in_memory_db(self):
        t = SQLiteTransport(":memory:")
        t.register_target("b")
        t.send(env())
        assert t.receive(timeout=0.1) is not None

    def test_persistence_across_connections(self, tmp_path):
        db = str(tmp_path / "bus.db")
        t1 = SQLiteTransport(db)
        t1.send(env())
        t1.close()

        t2 = SQLiteTransport(db)
        t2.register_target("b")
        result = t2.receive(timeout=0.1)
        assert result is not None
        t2.close()

    def test_fifo_order(self, tmp_path):
        t = SQLiteTransport(str(tmp_path / "bus.db"))
        t.register_target("b")
        for i in range(4):
            t.send(env(msg=str(i)))
        received = []
        while True:
            r = t.receive(timeout=0.02)
            if r is None:
                break
            received.append(r.message)
        assert received == ["0", "1", "2", "3"]

    def test_multiple_targets_on_one_instance(self, tmp_path):
        db = str(tmp_path / "bus.db")
        sender = SQLiteTransport(db)
        multi = SQLiteTransport(db)
        multi.register_target("alpha")
        multi.register_target("beta")

        sender.send(env(to="alpha", msg="for alpha"))
        sender.send(env(to="beta", msg="for beta"))

        msgs = set()
        for _ in range(2):
            r = multi.receive(timeout=0.1)
            assert r is not None
            msgs.add(r.message)
        assert msgs == {"for alpha", "for beta"}
