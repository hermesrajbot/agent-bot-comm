from agent_bus import LocalRouter, MessageEnvelope


def test_routes_to_matching_subscriber():
    router = LocalRouter()
    received = []
    router.subscribe("reviewer", received.append)

    env = MessageEnvelope(message_from="coder", message_to="reviewer", message="review this")
    assert router.route(env) is True
    assert received == [env]


def test_does_not_route_to_non_matching_subscriber():
    router = LocalRouter()
    received = []
    router.subscribe("reviewer", received.append)

    env = MessageEnvelope(message_from="planner", message_to="coder", message="do this")
    assert router.route(env) is False
    assert received == []


def test_no_subscribers_returns_false():
    router = LocalRouter()
    env = MessageEnvelope(message_from="a", message_to="b", message="hi")
    assert router.route(env) is False


def test_unsubscribe_stops_delivery():
    router = LocalRouter()
    received = []
    router.subscribe("agent-a", received.append)
    router.unsubscribe("agent-a")

    env = MessageEnvelope(message_from="sender", message_to="agent-a", message="hi")
    assert router.route(env) is False
    assert received == []


def test_multiple_subscribers_only_target_receives():
    router = LocalRouter()
    inbox_a, inbox_b = [], []
    router.subscribe("agent-a", inbox_a.append)
    router.subscribe("agent-b", inbox_b.append)

    env = MessageEnvelope(message_from="sender", message_to="agent-b", message="for b only")
    router.route(env)

    assert inbox_a == []
    assert len(inbox_b) == 1
    assert inbox_b[0].message == "for b only"


def test_latest_handler_replaces_previous():
    router = LocalRouter()
    first, second = [], []
    router.subscribe("agent-x", first.append)
    router.subscribe("agent-x", second.append)

    env = MessageEnvelope(message_from="s", message_to="agent-x", message="ping")
    router.route(env)

    assert first == []
    assert len(second) == 1
