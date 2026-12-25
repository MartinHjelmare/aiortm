"""Provide a CLI for aiortm."""

import asyncio
from collections.abc import Callable, Coroutine
import json
import logging
import os
from pathlib import Path
from typing import Annotated, Any, cast
import webbrowser

import aiohttp
from rich import print as rich_print
import typer

from aiortm.client import Auth
from aiortm.exceptions import AioRTMError

cli = typer.Typer()

DEFAULT_CREDENTIALS_FILE = Path("credentials.json")
# The library sets these parameters itself, or uses the names as arguments.
RESERVED_METHOD_PARAMS = frozenset(
    {"api_key", "api_method", "api_sig", "auth_token", "format", "method", "self"},
)


@cli.callback()
def main(
    *,
    debug: Annotated[
        bool,
        typer.Option("--debug", help="Enable debug logging."),
    ] = False,
) -> None:
    """Use the Remember The Milk API."""
    if debug:
        logging.basicConfig(level=logging.DEBUG)


def load_credentials(path: Path) -> dict[str, str]:
    """Load credentials from a JSON file, or return an empty dict if absent."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except OSError as err:
        typer.echo(f"Error: Cannot read credentials file {path}: {err}", err=True)
        raise typer.Exit(code=1) from err
    except json.JSONDecodeError as err:
        typer.echo(f"Error: Invalid credentials file {path}: {err}", err=True)
        raise typer.Exit(code=1) from err


def resolve_credentials(
    credentials_file: Path,
    api_key: str | None,
    secret: str | None,
    token: str | None = None,
    *,
    require_token: bool,
) -> tuple[str, str, str | None]:
    """Merge CLI options over file values; error if a required value is missing."""
    stored = load_credentials(credentials_file)
    api_key = api_key or stored.get("api_key")
    secret = secret or stored.get("secret")
    token = token or stored.get("token")

    missing = [
        name
        for name, value, required in (
            ("--api-key", api_key, True),
            ("--secret", secret, True),
            ("--token", token, require_token),
        )
        if required and not value
    ]
    if missing:
        typer.echo(
            f"Error: Missing credentials: {', '.join(missing)}. "
            f"Pass them as options or add them to {credentials_file}.",
            err=True,
        )
        raise typer.Exit(code=1)
    return cast("str", api_key), cast("str", secret), token


def save_credentials(path: Path, api_key: str, secret: str, token: str) -> None:
    """Write credentials to a JSON file with owner-only permissions."""
    data = json.dumps(
        {"api_key": api_key, "secret": secret, "token": token},
        indent=2,
    )
    # Create a new file with owner-only permissions from the start.
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as file:
        # An existing file keeps its mode with os.open: change it before writing.
        os.fchmod(file.fileno(), 0o600)
        file.write(data)


def parse_method_params(args: list[str]) -> dict[str, str]:
    """Parse extra arguments in the format param_name=param_value."""
    params: dict[str, str] = {}
    for item in args:
        name, separator, value = item.partition("=")
        name = name.lstrip("-")
        if not separator or not name:
            typer.echo(
                f"Error: Invalid parameter {item!r}. "
                "Pass parameters as param_name=param_value.",
                err=True,
            )
            raise typer.Exit(code=1)
        if name in RESERVED_METHOD_PARAMS:
            typer.echo(
                f"Error: Invalid parameter {item!r}. "
                f"The parameter name {name!r} is reserved.",
                err=True,
            )
            raise typer.Exit(code=1)
        params[name] = value
    return params


@cli.command()
def authorize(
    api_key: Annotated[
        str | None,
        typer.Option("--api-key", "-k", help="API key."),
    ] = None,
    secret: Annotated[
        str | None,
        typer.Option("--secret", "-s", help="Shared secret."),
    ] = None,
    credentials_file: Annotated[
        Path,
        typer.Option("--credentials-file", "-c", help="Path to credentials JSON file."),
    ] = DEFAULT_CREDENTIALS_FILE,
) -> None:
    """Authorize the app."""
    api_key_r, secret_r, _ = resolve_credentials(
        credentials_file,
        api_key,
        secret,
        require_token=False,
    )
    run_app(authorize_app, api_key_r, secret_r, credentials_file)


@cli.command()
def check_token(
    api_key: Annotated[
        str | None,
        typer.Option("--api-key", "-k", help="API key."),
    ] = None,
    secret: Annotated[
        str | None,
        typer.Option("--secret", "-s", help="Shared secret."),
    ] = None,
    token: Annotated[
        str | None,
        typer.Option("--token", "-t", help="Authentication token."),
    ] = None,
    credentials_file: Annotated[
        Path,
        typer.Option("--credentials-file", "-c", help="Path to credentials JSON file."),
    ] = DEFAULT_CREDENTIALS_FILE,
) -> None:
    """Check if the authentication token is valid."""
    api_key_r, secret_r, token_r = resolve_credentials(
        credentials_file,
        api_key,
        secret,
        token,
        require_token=True,
    )
    run_app(check_auth_token, api_key_r, secret_r, token=token_r)


@cli.command(
    context_settings={"allow_extra_args": True, "ignore_unknown_options": True},
)
def api_method(
    ctx: typer.Context,
    method: Annotated[
        str,
        typer.Argument(
            help=(
                "The method to run. "
                "Pass parameters as param_name=param_value after the method name."
            ),
        ),
    ],
    api_key: Annotated[
        str | None,
        typer.Option("--api-key", "-k", help="API key."),
    ] = None,
    secret: Annotated[
        str | None,
        typer.Option("--secret", "-s", help="Shared secret."),
    ] = None,
    token: Annotated[
        str | None,
        typer.Option("--token", "-t", help="Authentication token."),
    ] = None,
    credentials_file: Annotated[
        Path,
        typer.Option("--credentials-file", "-c", help="Path to credentials JSON file."),
    ] = DEFAULT_CREDENTIALS_FILE,
) -> None:
    """Run an arbitrary API method."""
    method_params = parse_method_params(ctx.args)
    api_key_r, secret_r, token_r = resolve_credentials(
        credentials_file,
        api_key,
        secret,
        token,
        require_token=True,
    )
    run_app(
        run_method,
        api_key_r,
        secret_r,
        token=token_r,
        method=method,
        params=method_params,
    )


def run_app(
    command: Callable[..., Coroutine[Any, Any, None]],
    *args: Any,  # noqa: ANN401
    **kwargs: Any,  # noqa: ANN401
) -> None:
    """Run the app."""
    rich_print("Starting app")
    try:
        asyncio.run(command(*args, **kwargs))
    except KeyboardInterrupt:
        pass
    except AioRTMError as err:
        typer.echo(f"Error: {err}", err=True)
        raise typer.Exit(code=1) from err
    finally:
        rich_print("Exiting app")


async def authorize_app(api_key: str, secret: str, credentials_file: Path) -> None:
    """Authorize the application."""
    async with aiohttp.ClientSession() as session:
        auth = Auth(client_session=session, api_key=api_key, shared_secret=secret)

        url, frob = await auth.authenticate_desktop()
        await asyncio.to_thread(webbrowser.open, url)

        if not typer.confirm("Have you authorized this app at RTM?"):
            rich_print("Exiting")
            return

        result = await auth.get_token(frob)
        token = result["token"]

        save_credentials(credentials_file, api_key, secret, token)
        rich_print(f"Token: {token}")
        rich_print(f"Saved credentials to {credentials_file}")


async def check_auth_token(api_key: str, secret: str, token: str) -> None:
    """Check the authentication token."""
    async with aiohttp.ClientSession() as session:
        auth = Auth(
            client_session=session,
            api_key=api_key,
            shared_secret=secret,
            auth_token=token,
        )

        result = await auth.check_token()

        rich_print(f"Token is valid: {result}")


async def run_method(
    api_key: str,
    secret: str,
    token: str,
    method: str,
    params: dict[str, str],
) -> None:
    """Run an API method."""
    async with aiohttp.ClientSession() as session:
        auth = Auth(
            client_session=session,
            api_key=api_key,
            shared_secret=secret,
            auth_token=token,
        )

        result = await auth.call_api_auth(method, **params)

        rich_print(f"Method result: {result}")
