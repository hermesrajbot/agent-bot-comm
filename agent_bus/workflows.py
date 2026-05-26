from __future__ import annotations

import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import MessageBus, MessageEnvelope, SQLiteTransport


@dataclass(frozen=True)
class AgentSpec:
    name: str
    role_text: str
    next_target: str | None
    next_message: str | None


AGENT_SPECS: tuple[AgentSpec, ...] = (
    AgentSpec(
        name="atlas-screen",
        role_text="Role: fast stock screener. I narrow the universe and pass top candidates onward.",
        next_target="atlas-analyst",
        next_message="write your name in atlas-analyst.md and explain your role",
    ),
    AgentSpec(
        name="atlas-analyst",
        role_text="Role: fundamental analyst. I read filings, build a thesis, and identify key metrics and risks.",
        next_target="atlas-guard",
        next_message="write your name in atlas-guard.md and explain your role",
    ),
    AgentSpec(
        name="atlas-guard",
        role_text="Role: contrarian reviewer. I stress-test the thesis, look for weak assumptions, and flag failure modes.",
        next_target=None,
        next_message=None,
    ),
)

SMOKE_INITIAL_MESSAGE = "write your name in atlas-screen.md and explain your role"


def _stock_research_initial_message(ticker: str | None) -> str:
    if ticker:
        normalized = ticker.upper()
        return (
            f"Kick off a stock research pass on {normalized}; "
            f"write your name in atlas-screen.md and explain your role"
        )
    return "Kick off a stock research pass on a potential compounder; write your name in atlas-screen.md and explain your role"


def _write_role_file(output_dir: Path, agent_name: str, role_text: str) -> Path:
    path = output_dir / f"{agent_name}.md"
    path.write_text(f"#{agent_name}\n\n{role_text}\n", encoding="utf-8")
    return path


def _run_agent_chain(
    *,
    initial_message: str,
    output_dir: str | Path | None = None,
    db_path: str | Path | None = None,
    timeout: float = 5.0,
) -> dict[str, object]:
    root = Path(output_dir) if output_dir is not None else Path(tempfile.mkdtemp(prefix="agent-bot-comm-smoke-"))
    root.mkdir(parents=True, exist_ok=True)
    db_file = Path(db_path) if db_path is not None else root / "bus.db"

    seen: list[tuple[str, str, str, str]] = []
    lock = threading.Lock()
    done = threading.Event()

    def note(label: str, env: MessageEnvelope) -> None:
        with lock:
            seen.append((label, env.message_from, env.message_to, env.message))

    buses = {spec.name: MessageBus(SQLiteTransport(str(db_file))) for spec in AGENT_SPECS}

    def make_handler(spec: AgentSpec) -> Callable[[MessageEnvelope], None]:
        def handler(env: MessageEnvelope) -> None:
            note(spec.name, env)
            _write_role_file(root, spec.name, spec.role_text)

            if spec.next_target and spec.next_message:
                buses[spec.name].publish(
                    MessageEnvelope(
                        message_from=spec.name,
                        message_to=spec.next_target,
                        message=spec.next_message,
                    )
                )
            else:
                done.set()

        return handler

    for spec in AGENT_SPECS:
        buses[spec.name].subscribe(spec.name, make_handler(spec))

    with buses["atlas-screen"], buses["atlas-analyst"], buses["atlas-guard"]:
        buses["atlas-screen"].publish(
            MessageEnvelope(
                message_from="coordinator",
                message_to="atlas-screen",
                message=initial_message,
            )
        )
        if not done.wait(timeout=timeout):
            raise TimeoutError("smoke comm did not finish in time")

    return {
        "output_dir": str(root),
        "db_path": str(db_file),
        "messages": seen,
        "files": [str(root / f"{spec.name}.md") for spec in AGENT_SPECS],
    }


def run_smoke_comm(
    *,
    output_dir: str | Path | None = None,
    db_path: str | Path | None = None,
    timeout: float = 5.0,
) -> dict[str, object]:
    """Run the three-agent smoke workflow over the local bus.

    The agents write their names and role descriptions to markdown files,
    then hand off a message to the next agent using exact target matching.
    """

    return _run_agent_chain(
        initial_message=SMOKE_INITIAL_MESSAGE,
        output_dir=output_dir,
        db_path=db_path,
        timeout=timeout,
    )


def run_stock_research_kickoff(
    *,
    output_dir: str | Path | None = None,
    db_path: str | Path | None = None,
    timeout: float = 5.0,
    ticker: str | None = None,
) -> dict[str, object]:
    """Run the stock-research kickoff variant over the local bus."""

    return _run_agent_chain(
        initial_message=_stock_research_initial_message(ticker),
        output_dir=output_dir,
        db_path=db_path,
        timeout=timeout,
    )
