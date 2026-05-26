import pytest
from pydantic import ValidationError

from agent_bus import MessageEnvelope


def test_valid_envelope():
    env = MessageEnvelope(message_from="planner", message_to="coder-1", message="hello")
    assert env.message_from == "planner"
    assert env.message_to == "coder-1"
    assert env.message == "hello"


def test_empty_message_from_raises():
    with pytest.raises(ValidationError):
        MessageEnvelope(message_from="", message_to="coder", message="hi")


def test_whitespace_message_from_raises():
    with pytest.raises(ValidationError):
        MessageEnvelope(message_from="   ", message_to="coder", message="hi")


def test_empty_message_to_raises():
    with pytest.raises(ValidationError):
        MessageEnvelope(message_from="planner", message_to="", message="hi")


def test_empty_message_raises():
    with pytest.raises(ValidationError):
        MessageEnvelope(message_from="planner", message_to="coder", message="")


def test_oversized_message_raises():
    with pytest.raises(ValidationError):
        MessageEnvelope(
            message_from="a",
            message_to="b",
            message="x" * (64 * 1024 + 1),
        )


def test_message_at_size_limit_is_accepted():
    MessageEnvelope(
        message_from="a",
        message_to="b",
        message="x" * (64 * 1024),
    )
