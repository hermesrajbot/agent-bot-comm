# agent-bot-comm

Local-only message bus for Hermes agents running on the same VPS or Docker host.

## Quick start

```python
from agent_bus import MessageBus, MessageEnvelope
from agent_bus.transport import SQLiteTransport

# --- process A: subscriber ---
bus = MessageBus(SQLiteTransport("/var/run/hermes/bus.db"))
bus.subscribe("reviewer", lambda env: print(env.message))
bus.start()

# --- process B: publisher ---
bus = MessageBus(SQLiteTransport("/var/run/hermes/bus.db"))
with bus:
    bus.publish(MessageEnvelope(
        message_from="coder-1",
        message_to="reviewer",
        message="patch ready for review",
    ))
```

## Message format

```python
MessageEnvelope(
    message_from="planner",   # sender agent name
    message_to="coder-1",     # recipient agent name (exact match)
    message="implement X",    # payload string, max 64 KB
)
```

All three fields are required and must be non-empty strings.

## Architecture

```
 process A                       process B
 ─────────                       ─────────
 MessageBus                      MessageBus
  └─ SQLiteTransport ──────────── SQLiteTransport
          │            shared          │
          └──────── bus.db ───────────┘
                  (SQLite WAL)
```

### Why SQLite instead of a Unix socket or localhost broker

| Concern | SQLite file | Unix socket / localhost broker |
|---|---|---|
| Extra process | None | Requires a long-running broker |
| Startup order | Any order | Broker must start first |
| Pending messages | Survive restarts | Lost if broker is down |
| Docker support | Mount the same volume | Needs network or socket bind-mount |
| Concurrent access | WAL mode, safe | N/A |

For one VPS or a single Docker host, the SQLite approach is strictly simpler: no broker to manage, no port to open, and messages are durable by default.

### Cross-process delivery guarantee

Each `SQLiteTransport` instance knows which agent names it serves (set via
`subscribe()`).  `receive()` queries only for `message_to IN (registered_targets)`,
so two processes sharing the same file never race for the same message—each only
fetches messages addressed to it.

```
publisher                  bus.db                  subscriber ("reviewer")
    │                         │                            │
    │  INSERT delivered=0     │                            │
    │────────────────────────>│                            │
    │                         │  SELECT WHERE              │
    │                         │  message_to='reviewer'     │
    │                         │<───────────────────────────│
    │                         │  UPDATE delivered=1        │
    │                         │────────────────────────── >│
    │                         │  ← MessageEnvelope         │
```

### Dispatch polling

The `MessageBus` dispatch thread calls `transport.receive(timeout=0.1)` in a
loop.  When nothing is found the transport yields the CPU for 100 ms, giving
10 Hz effective throughput with negligible CPU overhead.

## Transports

### `InProcessTransport` (default)

`threading.Queue`-backed in-memory transport.  Use this when all agents live in
the same Python process.  Fast, zero-latency, no persistence.

```python
bus = MessageBus()  # uses InProcessTransport by default
```

### `SQLiteTransport`

File-backed persistent queue.  Use this when agents run in separate processes.

```python
from agent_bus.transport import SQLiteTransport
bus = MessageBus(SQLiteTransport("/path/to/bus.db"))
```

- Pass the same path in every process.
- Use `:memory:` for isolated single-process tests.
- Call `purge_delivered()` periodically on long-running deployments to reclaim
  disk space (delivered messages are marked but not deleted automatically).

## Docker usage

Mount a named volume so all containers see the same file:

```yaml
# docker-compose.yml
services:
  agent-a:
    volumes: [bus-data:/var/run/hermes]
  agent-b:
    volumes: [bus-data:/var/run/hermes]
volumes:
  bus-data:
```

Both containers open `SQLiteTransport("/var/run/hermes/bus.db")` and
communicate without any network configuration.

## API reference

### `MessageEnvelope`

| Field | Type | Constraint |
|---|---|---|
| `message_from` | `str` | non-empty, stripped |
| `message_to` | `str` | non-empty, stripped |
| `message` | `str` | non-empty, ≤ 64 KB |

### `MessageBus`

| Method | Description |
|---|---|
| `subscribe(name, handler)` | Register a handler for messages addressed to `name` |
| `unsubscribe(name)` | Remove the handler for `name` |
| `publish(envelope)` | Send a message (may be called before `start()`) |
| `start()` | Start the background dispatch thread |
| `stop(timeout=2.0)` | Stop dispatch and close the transport |

Implements the context manager protocol (`with MessageBus(...) as bus:`).

### `SQLiteTransport`

| Method | Description |
|---|---|
| `purge_delivered()` | Delete delivered messages; returns count removed |
| `close()` | Close the database connection |

## On-demand comm launcher

This workflow is *not* a daemon. Any agent can initiate it on demand by calling the library function or the CLI.

### CLI

```bash
agent-bot-comm smoke
# or
uv run agent-bot-comm smoke
# or
python -m agent_bus smoke

# stock-research kickoff variant
agent-bot-comm kickoff
agent-bot-comm kickoff --ticker TSLA
```

By default the command writes the role files into a fresh temporary directory and prints the path. You can override the destination:

```bash
agent-bot-comm smoke --output-dir ./comm-demo
agent-bot-comm kickoff --output-dir ./stock-demo
agent-bot-comm kickoff --ticker TSLA --output-dir ./tsla-demo
```

### Library

```python
from agent_bus import run_smoke_comm, run_stock_research_kickoff

result = run_smoke_comm(output_dir="./comm-demo")
print(result["output_dir"])

kickoff = run_stock_research_kickoff(output_dir="./stock-demo")
print(kickoff["output_dir"])
```

## Run tests

```bash
uv run pytest -v
```

## Design spec

`/opt/data/home/local-agent-message-bus-spec.md`
