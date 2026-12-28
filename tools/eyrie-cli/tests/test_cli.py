from click.testing import CliRunner

from eyrie_cli.api.client import EyrieAPIClient
from eyrie_cli.cli import cli


def test_connection_failure_exits_with_an_error():
    result = CliRunner().invoke(cli, ['test-connection', '--api', 'http://127.0.0.1:9/api'])

    assert result.exit_code == 1
    assert 'Connection failed' in result.output


def test_authentication_failure_exits_with_an_error(monkeypatch):
    monkeypatch.setattr(EyrieAPIClient, 'test_connection', lambda self: True)
    monkeypatch.setattr(EyrieAPIClient, 'authenticate', lambda self: False)

    result = CliRunner().invoke(cli, ['test-connection', '--username', 'admin', '--password', 'wrong'])

    assert result.exit_code == 1
    assert 'authentication failed' in result.output
