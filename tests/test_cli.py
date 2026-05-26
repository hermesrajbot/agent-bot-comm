from __future__ import annotations

from pathlib import Path
from typing import Any, cast

from agent_bus.cli import main
from agent_bus.workflows import run_smoke_comm, run_stock_research_kickoff


def test_run_smoke_comm_writes_role_files(tmp_path: Path):
    result = cast(dict[str, Any], run_smoke_comm(output_dir=tmp_path, db_path=tmp_path / "bus.db", timeout=3.0))

    expected_files = [tmp_path / "atlas-screen.md", tmp_path / "atlas-analyst.md", tmp_path / "atlas-guard.md"]
    assert [Path(p) for p in cast(list[str], result["files"])] == expected_files
    for path in expected_files:
        assert path.exists()
        assert path.read_text(encoding="utf-8").startswith(f"#{path.stem}\n")

    messages = cast(list[tuple[str, str, str, str]], result["messages"])
    assert messages[0][0] == "atlas-screen"
    assert messages[0][1] == "coordinator"
    assert messages[1][0] == "atlas-analyst"
    assert messages[2][0] == "atlas-guard"


def test_cli_smoke_command_outputs_summary(tmp_path: Path, capsys):
    exit_code = main([
        "smoke",
        "--output-dir",
        str(tmp_path),
        "--db-path",
        str(tmp_path / "bus.db"),
        "--timeout",
        "3",
    ])

    captured = capsys.readouterr().out
    assert exit_code == 0
    assert "output_dir:" in captured
    assert "db_path:" in captured
    assert "atlas-screen" in captured
    assert "atlas-analyst" in captured
    assert "atlas-guard" in captured


def test_run_stock_research_kickoff_uses_stock_prompt(tmp_path: Path):
    result = cast(
        dict[str, Any],
        run_stock_research_kickoff(output_dir=tmp_path, db_path=tmp_path / "bus.db", timeout=3.0),
    )

    messages = cast(list[tuple[str, str, str, str]], result["messages"])
    assert len(messages) == 3
    assert "stock research" in messages[0][3].lower()
    assert "atlas-screen" in messages[0][3]
    assert "atlas-analyst" in messages[1][3]
    assert "atlas-guard" in messages[2][3]


def test_run_stock_research_kickoff_supports_ticker(tmp_path: Path):
    result = cast(
        dict[str, Any],
        run_stock_research_kickoff(
            output_dir=tmp_path,
            db_path=tmp_path / "bus.db",
            timeout=3.0,
            ticker="TSLA",
        ),
    )

    messages = cast(list[tuple[str, str, str, str]], result["messages"])
    assert "TSLA" in messages[0][3]
    assert "tsla" in messages[0][3].lower()


def test_cli_kickoff_command_outputs_summary(tmp_path: Path, capsys):
    exit_code = main([
        "kickoff",
        "--output-dir",
        str(tmp_path),
        "--db-path",
        str(tmp_path / "bus.db"),
        "--timeout",
        "3",
    ])

    captured = capsys.readouterr().out
    assert exit_code == 0
    assert "stock research" in captured.lower()
    assert "atlas-screen" in captured
    assert "atlas-analyst" in captured
    assert "atlas-guard" in captured


def test_cli_kickoff_command_supports_ticker(tmp_path: Path, capsys):
    exit_code = main([
        "kickoff",
        "--ticker",
        "TSLA",
        "--output-dir",
        str(tmp_path),
        "--db-path",
        str(tmp_path / "bus.db"),
        "--timeout",
        "3",
    ])

    captured = capsys.readouterr().out
    assert exit_code == 0
    assert "TSLA" in captured
    assert "tsla" in captured.lower()
