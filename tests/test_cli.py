from typer.testing import CliRunner

from study_state.cli import app


def test_cli_help_smoke() -> None:
    result = CliRunner().invoke(app, ["--help"])

    assert result.exit_code == 0
    assert "init-check" in result.output
    assert "api" in result.output
    assert "report" in result.output


def test_cli_exposes_no_manual_state_mutation_commands() -> None:
    runner = CliRunner()

    for command in ("end-session", "topic", "exam", "snapshot"):
        result = runner.invoke(app, [command, "--help"])
        assert result.exit_code != 0
