"""Test the CLI."""

from collections.abc import Callable
import json
import logging
import os
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
from aiointercept import aiointercept
import pytest
import typer
from typer.testing import CliRunner

from aiortm.cli import (
    DEFAULT_CREDENTIALS_FILE,
    authorize_app,
    check_auth_token,
    cli,
    load_credentials,
    resolve_credentials,
    run_method,
    save_credentials,
)
from aiortm.exceptions import APIAuthError, TransportError
from aiortm.model.auth import AuthResponse, AuthUserResponse

from .util import load_fixture

runner = CliRunner()


@pytest.fixture
def credentials_file(tmp_path: Path) -> Path:
    """Return a credentials file with all credentials."""
    creds_file = tmp_path / "credentials.json"
    creds_file.write_text(
        json.dumps(
            {
                "api_key": "test-api-key",
                "secret": "test-shared-secret",
                "token": "test-token",
            },
        ),
        encoding="utf-8",
    )
    return creds_file


def test_help() -> None:
    """The help message includes the CLI name."""
    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert "Authorize the app." in result.stdout


def test_default_credentials_file() -> None:
    """The default credentials file path is credentials.json in the CWD."""
    assert Path("credentials.json") == DEFAULT_CREDENTIALS_FILE


def test_load_credentials_missing_file(tmp_path: Path) -> None:
    """Loading credentials from a missing file returns an empty dict."""
    result = load_credentials(tmp_path / "nonexistent.json")
    assert result == {}


def test_load_credentials_valid_file(tmp_path: Path) -> None:
    """Loading credentials from a valid JSON file returns the stored values."""
    creds_file = tmp_path / "credentials.json"
    creds_file.write_text(
        json.dumps({"api_key": "k", "secret": "s", "token": "t"}),
        encoding="utf-8",
    )
    assert load_credentials(creds_file) == {"api_key": "k", "secret": "s", "token": "t"}


def test_load_credentials_invalid_json(tmp_path: Path) -> None:
    """Loading credentials from an invalid JSON file exits with an error."""
    creds_file = tmp_path / "credentials.json"
    creds_file.write_text("not json", encoding="utf-8")
    with pytest.raises(typer.Exit) as exc_info:
        load_credentials(creds_file)
    assert exc_info.value.exit_code == 1


def test_resolve_credentials_from_file(tmp_path: Path) -> None:
    """Credentials are resolved from the file when CLI options are None."""
    creds_file = tmp_path / "credentials.json"
    creds_file.write_text(
        json.dumps(
            {"api_key": "file-key", "secret": "file-secret", "token": "file-token"},
        ),
        encoding="utf-8",
    )
    api_key, secret, token = resolve_credentials(
        creds_file,
        None,
        None,
        None,
        require_token=True,
    )
    assert api_key == "file-key"
    assert secret == "file-secret"
    assert token == "file-token"


def test_resolve_credentials_cli_overrides_file(tmp_path: Path) -> None:
    """CLI options take precedence over values in the credentials file."""
    creds_file = tmp_path / "credentials.json"
    creds_file.write_text(
        json.dumps(
            {"api_key": "file-key", "secret": "file-secret", "token": "file-token"},
        ),
        encoding="utf-8",
    )
    api_key, secret, token = resolve_credentials(
        creds_file,
        "cli-key",
        None,
        None,
        require_token=True,
    )
    assert api_key == "cli-key"
    assert secret == "file-secret"
    assert token == "file-token"


def test_resolve_credentials_missing_exits(tmp_path: Path) -> None:
    """typer.Exit is raised when required credentials are missing."""
    creds_file = tmp_path / "nonexistent.json"
    with pytest.raises(typer.Exit) as exc_info:
        resolve_credentials(creds_file, None, None, None, require_token=True)
    assert exc_info.value.exit_code == 1


def test_resolve_credentials_no_token_not_required(tmp_path: Path) -> None:
    """Missing token does not cause an error when require_token is False."""
    creds_file = tmp_path / "credentials.json"
    creds_file.write_text(
        json.dumps({"api_key": "k", "secret": "s"}),
        encoding="utf-8",
    )
    api_key, secret, token = resolve_credentials(
        creds_file,
        None,
        None,
        require_token=False,
    )
    assert api_key == "k"
    assert secret == "s"
    assert token is None


def test_check_token_from_file(tmp_path: Path) -> None:
    """check-token reads credentials from the file when no options are passed."""
    creds_file = tmp_path / "credentials.json"
    creds_file.write_text(
        json.dumps(
            {
                "api_key": "test-api-key",
                "secret": "test-shared-secret",
                "token": "test-token",
            },
        ),
        encoding="utf-8",
    )
    mock = AsyncMock()
    with patch("aiortm.cli.check_auth_token", mock):
        result = runner.invoke(
            cli,
            ["check-token", "--credentials-file", str(creds_file)],
        )
    assert result.exit_code == 0
    mock.assert_awaited_once_with(
        "test-api-key",
        "test-shared-secret",
        token="test-token",
    )


def test_check_token_missing_credentials(tmp_path: Path) -> None:
    """check-token exits with an error when no credentials are available."""
    creds_file = tmp_path / "nonexistent.json"
    result = runner.invoke(
        cli,
        ["check-token", "--credentials-file", str(creds_file)],
    )
    assert result.exit_code != 0
    assert "Missing credentials" in result.output


def test_check_token_cli_overrides_file(tmp_path: Path) -> None:
    """CLI --api-key takes precedence over the api_key in the credentials file."""
    creds_file = tmp_path / "credentials.json"
    creds_file.write_text(
        json.dumps(
            {
                "api_key": "file-key",
                "secret": "test-shared-secret",
                "token": "test-token",
            },
        ),
        encoding="utf-8",
    )
    mock = AsyncMock()
    with patch("aiortm.cli.check_auth_token", mock):
        result = runner.invoke(
            cli,
            [
                "check-token",
                "--api-key",
                "cli-key",
                "--credentials-file",
                str(creds_file),
            ],
        )
    assert result.exit_code == 0
    mock.assert_awaited_once_with(
        "cli-key",
        "test-shared-secret",
        token="test-token",
    )


def test_authorize_writes_credentials_file(tmp_path: Path) -> None:
    """Credentials are saved to the JSON file after a successful authorize run."""
    creds_file = tmp_path / "credentials.json"
    mock_auth_cls = MagicMock()
    mock_auth = mock_auth_cls.return_value
    mock_auth.authenticate_desktop = AsyncMock(
        return_value=("https://example.com/auth", "test-frob"),
    )
    mock_auth.get_token = AsyncMock(
        return_value=AuthResponse(
            token="new-token",
            perms="delete",
            user=AuthUserResponse(id="1", username="user", fullname="User"),
        ),
    )

    with (
        patch("aiortm.cli.Auth", mock_auth_cls),
        patch("webbrowser.open"),
    ):
        result = runner.invoke(
            cli,
            [
                "authorize",
                "--api-key",
                "test-api-key",
                "--secret",
                "test-secret",
                "--credentials-file",
                str(creds_file),
            ],
            input="y\n",
        )

    assert result.exit_code == 0, result.output
    assert creds_file.is_file()
    data = json.loads(creds_file.read_text(encoding="utf-8"))
    assert data["api_key"] == "test-api-key"
    assert data["secret"] == "test-secret"
    assert data["token"] == "new-token"
    assert oct(creds_file.stat().st_mode)[-3:] == "600"


def test_load_credentials_unreadable_file(tmp_path: Path) -> None:
    """Loading credentials from a path that cannot be read exits with an error."""
    with pytest.raises(typer.Exit) as exc_info:
        load_credentials(tmp_path)
    assert exc_info.value.exit_code == 1


def test_save_credentials_creates_file_with_owner_only_mode(tmp_path: Path) -> None:
    """A new credentials file is opened with mode 0o600."""
    creds_file = tmp_path / "credentials.json"
    real_open = os.open

    with patch("aiortm.cli.os.open", wraps=real_open) as mock_open:
        save_credentials(creds_file, "k", "s", "t")

    mock_open.assert_called_once_with(
        creds_file,
        os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
        0o600,
    )
    assert creds_file.stat().st_mode & 0o777 == 0o600
    assert json.loads(creds_file.read_text(encoding="utf-8")) == {
        "api_key": "k",
        "secret": "s",
        "token": "t",
    }


def test_save_credentials_existing_file_mode(tmp_path: Path) -> None:
    """An existing credentials file with a wider mode gets mode 0o600."""
    creds_file = tmp_path / "credentials.json"
    creds_file.write_text("old content that is longer than the new", encoding="utf-8")
    creds_file.chmod(0o644)

    save_credentials(creds_file, "k", "s", "t")

    assert creds_file.stat().st_mode & 0o777 == 0o600
    assert json.loads(creds_file.read_text(encoding="utf-8")) == {
        "api_key": "k",
        "secret": "s",
        "token": "t",
    }


@pytest.mark.parametrize(
    ("args", "expected_params"),
    [
        ([], {}),
        (["list_id=1", "name=x"], {"list_id": "1", "name": "x"}),
        (["filter=name=x"], {"filter": "name=x"}),
        (["name=task-"], {"name": "task-"}),
        (["--name=-x-"], {"name": "-x-"}),
        (["name="], {"name": ""}),
        (
            ["command=x", "secret=y", "token=z"],
            {"command": "x", "secret": "y", "token": "z"},
        ),
    ],
)
def test_api_method_params(
    credentials_file: Path,
    args: list[str],
    expected_params: dict[str, str],
) -> None:
    """api-method passes the extra arguments as method parameters."""
    mock = AsyncMock()
    with patch("aiortm.cli.run_method", mock):
        result = runner.invoke(
            cli,
            [
                "api-method",
                "rtm.tasks.getList",
                "--credentials-file",
                str(credentials_file),
                *args,
            ],
        )
    assert result.exit_code == 0, result.output
    mock.assert_awaited_once_with(
        "test-api-key",
        "test-shared-secret",
        token="test-token",
        method="rtm.tasks.getList",
        params=expected_params,
    )


@pytest.mark.parametrize(
    ("arg", "reason"),
    [
        ("name", "Pass parameters as param_name=param_value."),
        ("--name", "Pass parameters as param_name=param_value."),
        ("=x", "Pass parameters as param_name=param_value."),
        ("api_key=x", "The parameter name 'api_key' is reserved."),
        ("api_method=x", "The parameter name 'api_method' is reserved."),
        ("api_sig=x", "The parameter name 'api_sig' is reserved."),
        ("auth_token=x", "The parameter name 'auth_token' is reserved."),
        ("format=x", "The parameter name 'format' is reserved."),
        ("--method=x", "The parameter name 'method' is reserved."),
        ("self=x", "The parameter name 'self' is reserved."),
    ],
)
def test_api_method_invalid_param(
    credentials_file: Path,
    arg: str,
    reason: str,
) -> None:
    """api-method exits with an error for an invalid or reserved parameter."""
    mock = AsyncMock()
    with patch("aiortm.cli.run_method", mock):
        result = runner.invoke(
            cli,
            [
                "api-method",
                "rtm.tasks.getList",
                "--credentials-file",
                str(credentials_file),
                arg,
            ],
        )
    assert result.exit_code == 1
    assert f"Error: Invalid parameter {arg!r}. {reason}" in result.stderr
    assert "Traceback" not in result.output
    mock.assert_not_called()


@pytest.mark.parametrize(
    ("args", "debug_enabled"),
    [
        (["--debug"], True),
        ([], False),
    ],
)
def test_debug_option(
    credentials_file: Path,
    args: list[str],
    *,
    debug_enabled: bool,
) -> None:
    """The --debug option turns on debug logging."""
    with (
        patch("aiortm.cli.check_auth_token", AsyncMock()),
        patch("aiortm.cli.logging.basicConfig") as mock_basic_config,
    ):
        result = runner.invoke(
            cli,
            [*args, "check-token", "--credentials-file", str(credentials_file)],
        )
    assert result.exit_code == 0, result.output
    if debug_enabled:
        mock_basic_config.assert_called_once_with(level=logging.DEBUG)
    else:
        mock_basic_config.assert_not_called()


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (
            APIAuthError(98, "Login failed / Invalid auth token"),
            "Error: Login failed / Invalid auth token",
        ),
        (TransportError(aiohttp.ClientOSError("Boom")), "Error: Boom"),
    ],
)
def test_run_app_aiortm_error(
    credentials_file: Path,
    error: Exception,
    message: str,
) -> None:
    """An aiortm error is printed without a traceback and exits with code 1."""
    with patch("aiortm.cli.check_auth_token", AsyncMock(side_effect=error)):
        result = runner.invoke(
            cli,
            ["check-token", "--credentials-file", str(credentials_file)],
        )
    assert result.exit_code == 1
    assert message in result.stderr
    assert "Traceback" not in result.output
    assert "Exiting app" in result.stdout


def test_run_app_keyboard_interrupt(credentials_file: Path) -> None:
    """A keyboard interrupt stops the app without an error."""
    with patch(
        "aiortm.cli.check_auth_token",
        AsyncMock(side_effect=KeyboardInterrupt),
    ):
        result = runner.invoke(
            cli,
            ["check-token", "--credentials-file", str(credentials_file)],
        )
    assert result.exit_code == 0, result.output
    assert "Exiting app" in result.stdout


@pytest.fixture(name="get_frob", scope="module")
def get_frob_fixture() -> str:
    """Return a response for rtm.auth.getFrob."""
    return load_fixture("auth/get_frob.json")


@pytest.fixture(name="get_token", scope="module")
def get_token_fixture() -> str:
    """Return a response for rtm.auth.getToken."""
    return load_fixture("auth/get_token.json")


@pytest.fixture(name="check_token", scope="module")
def check_token_fixture() -> str:
    """Return a response for rtm.auth.checkToken."""
    return load_fixture("auth/check_token.json")


@pytest.mark.parametrize(
    ("confirm", "output", "saved"),
    [
        (True, "Token: test-token", True),
        (False, "Exiting", False),
    ],
)
async def test_authorize_app(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    mock_response: aiointercept,
    generate_url: Callable[..., str],
    get_frob: str,
    get_token: str,
    *,
    confirm: bool,
    output: str,
    saved: bool,
) -> None:
    """Test authorize_app with mocked API responses."""
    creds_file = tmp_path / "credentials.json"
    mock_response.get(
        generate_url(api_key="test-api-key", method="rtm.auth.getFrob"),
        body=get_frob,
    )
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            frob="test-frob",
            method="rtm.auth.getToken",
        ),
        body=get_token,
    )

    with (
        patch("aiortm.cli.webbrowser.open") as mock_open,
        patch("aiortm.cli.typer.confirm", return_value=confirm),
    ):
        await authorize_app("test-api-key", "test-shared-secret", creds_file)

    mock_open.assert_called_once()
    assert "frob=test-frob" in mock_open.call_args.args[0]
    assert output in capsys.readouterr().out
    assert creds_file.is_file() is saved
    if saved:
        assert json.loads(creds_file.read_text(encoding="utf-8")) == {
            "api_key": "test-api-key",
            "secret": "test-shared-secret",
            "token": "test-token",
        }


async def test_check_auth_token(
    capsys: pytest.CaptureFixture[str],
    mock_response: aiointercept,
    generate_url: Callable[..., str],
    check_token: str,
) -> None:
    """Test check_auth_token with a mocked API response."""
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            auth_token="test-token",
            method="rtm.auth.checkToken",
        ),
        body=check_token,
    )

    await check_auth_token("test-api-key", "test-shared-secret", "test-token")

    output = capsys.readouterr().out
    assert "Token is valid" in output
    assert "johnsmith" in output
    assert "test-token" not in output


async def test_run_method(
    capsys: pytest.CaptureFixture[str],
    mock_response: aiointercept,
    generate_url: Callable[..., str],
) -> None:
    """Test run_method with a mocked API response."""
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            auth_token="test-token",
            filter="name=x",
            method="rtm.tasks.getList",
        ),
        body=load_fixture("tasks/get_list.json"),
    )

    await run_method(
        "test-api-key",
        "test-shared-secret",
        "test-token",
        "rtm.tasks.getList",
        {"filter": "name=x"},
    )

    assert "Method result" in capsys.readouterr().out
