"""Test the exceptions module."""

from aiohttp import (
    ClientError,
    ClientResponseError,
    ConnectionTimeoutError,
    RequestInfo,
)
from multidict import CIMultiDict, CIMultiDictProxy
import pytest
from yarl import URL

from aiortm.exceptions import (
    TransportError,
    TransportResponseError,
    TransportTimeoutError,
)

BASE_URL = "https://api.rememberthemilk.com/services/rest/"
SECRET_URL = (
    f"{BASE_URL}?method=rtm.timelines.create&api_key=SECRETKEY&auth_token=SECRETTOKEN"
    "&format=json&api_sig=SECRETSIG"
)
SECRETS = ("SECRETKEY", "SECRETTOKEN", "SECRETSIG")
# yarl does not encode an apostrophe and parentheses in a query value.
APOSTROPHE_URL = str(
    URL(BASE_URL).with_query(
        {
            "method": "rtm.tasks.add",
            "name": "Bob's task (SECRETNAME)",
            "api_key": "SECRETKEY",
            "auth_token": "SECRETTOKEN",
            "format": "json",
            "api_sig": "SECRETSIG",
        },
    ),
)


def test_transport_response_error_text() -> None:
    """Test that the response error text has the status and no secrets."""
    url = URL(SECRET_URL)
    client_error = ClientResponseError(
        RequestInfo(url, "GET", CIMultiDictProxy(CIMultiDict()), url),
        (),
        status=502,
        message="Bad Gateway",
    )
    assert SECRETS[0] in str(client_error)

    error = TransportResponseError(client_error)

    assert str(error) == "502, message='Bad Gateway'"
    assert error.client_error is client_error


@pytest.mark.parametrize(
    ("client_error", "expected_text"),
    [
        (
            ClientError(f"Error for url='{SECRET_URL}' and {SECRET_URL} end"),
            f"Error for url='{BASE_URL}' and {BASE_URL} end",
        ),
        (
            ClientError(f"Error for url='{APOSTROPHE_URL}' and {APOSTROPHE_URL} end"),
            f"Error for url='{BASE_URL}' and {BASE_URL} end",
        ),
        (
            ClientError(f"{APOSTROPHE_URL} - Invalid URL"),
            f"{BASE_URL} - Invalid URL",
        ),
        (
            ClientError(f"Bad URL('{APOSTROPHE_URL}')"),
            f"Bad URL('{BASE_URL}')",
        ),
        (
            ClientError(
                f"Error for url='{APOSTROPHE_URL}', end with URL('{APOSTROPHE_URL}').",
            ),
            f"Error for url='{BASE_URL}', end with URL('{BASE_URL}').",
        ),
        (
            ClientError(f'Error for url="{APOSTROPHE_URL}"'),
            f'Error for url="{BASE_URL}"',
        ),
        (ClientError("Server disconnected"), "Server disconnected"),
        (ClientError(), "ClientError"),
    ],
)
def test_transport_error_text(client_error: ClientError, expected_text: str) -> None:
    """Test that the transport error text has no query string."""
    error = TransportError(client_error)

    assert str(error) == expected_text
    for secret in (*SECRETS, "SECRETNAME"):
        assert secret not in str(error)
    assert error.client_error is client_error


@pytest.mark.parametrize(
    ("client_error", "expected_text"),
    [
        (TimeoutError(), "TimeoutError"),
        (
            ConnectionTimeoutError(f"Connection timeout to host {SECRET_URL}"),
            f"Connection timeout to host {BASE_URL}",
        ),
    ],
)
def test_transport_timeout_error(
    client_error: TimeoutError,
    expected_text: str,
) -> None:
    """Test that the transport timeout error is a TimeoutError without secrets."""
    error = TransportTimeoutError(client_error)

    assert isinstance(error, TransportError)
    assert isinstance(error, TimeoutError)
    assert str(error) == expected_text
    for secret in SECRETS:
        assert secret not in str(error)
    assert error.client_error is client_error
