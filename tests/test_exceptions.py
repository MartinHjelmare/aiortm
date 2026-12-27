"""Test the exceptions module."""

from collections.abc import Callable
import copy
from datetime import UTC, datetime
import pickle
from unittest.mock import Mock, patch

from aiohttp import (
    ClientConnectorError,
    ClientError,
    ClientOSError,
    ClientPayloadError,
    ClientResponseError,
    ConnectionTimeoutError,
    InvalidUrlRedirectClientError,
    RequestInfo,
    ServerDisconnectedError,
    TooManyRedirects,
)
from aiohttp.http_exceptions import (
    BadStatusLine,
    HttpProcessingError,
    TransferEncodingError,
)
from multidict import CIMultiDict, CIMultiDictProxy
import pytest
from yarl import URL

from aiortm.exceptions import (
    RateLimitError,
    TransportAuthError,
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


def assert_no_client_error(error: TransportError, client_error: BaseException) -> None:
    """Assert that the error does not keep the client error."""
    assert not hasattr(error, "client_error")
    assert client_error not in error.args
    assert client_error not in vars(error).values()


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
    assert error.status == 502
    assert_no_client_error(error, client_error)


@pytest.mark.parametrize(
    ("status", "message", "expected_text"),
    [
        (
            400,
            (
                "Invalid character in chunk size:\n\n  "
                'b\'{"rsp":{"auth":{"token":"SECRETTOKEN"}}}\'\n    ^'
            ),
            "400, message='Bad Request'",
        ),
        (
            500,
            "SECRETTOKEN in the reason phrase",
            "500, message='Internal Server Error'",
        ),
        (0, "Too many redirects SECRETTOKEN", "0, message='ClientResponseError'"),
        (599, "SECRETTOKEN", "599, message='ClientResponseError'"),
    ],
)
def test_transport_response_error_text_has_no_response_data(
    status: int,
    message: str,
    expected_text: str,
) -> None:
    """Test that the response error text has only the status and its phrase."""
    url = URL(SECRET_URL)
    client_error = ClientResponseError(
        RequestInfo(url, "GET", CIMultiDictProxy(CIMultiDict()), url),
        (),
        status=status,
        message=message,
    )

    error = TransportResponseError(client_error)
    auth_error = TransportAuthError(client_error)
    rate_limit_error = RateLimitError(client_error)

    assert str(auth_error) == str(rate_limit_error) == expected_text
    assert "SECRETTOKEN" not in repr(auth_error) + repr(rate_limit_error)

    assert str(error) == expected_text
    assert "SECRETTOKEN" not in repr(error)
    assert error.status == status
    assert_no_client_error(error, client_error)


def test_transport_response_error_text_too_many_redirects() -> None:
    """Test the text of the error for too many redirects (status 0)."""
    url = URL(SECRET_URL)
    client_error = TooManyRedirects(
        RequestInfo(url, "GET", CIMultiDictProxy(CIMultiDict()), url),
        (),
    )

    error = TransportResponseError(client_error)

    assert str(error) == "0, message='TooManyRedirects'"
    assert error.status == 0


@pytest.mark.parametrize(
    ("client_error", "expected_text"),
    [
        (
            ClientOSError(f"Error for url='{SECRET_URL}' and {SECRET_URL} end"),
            f"Error for url='{BASE_URL}' and {BASE_URL} end",
        ),
        (
            ClientOSError(f"Error for url='{APOSTROPHE_URL}' and {APOSTROPHE_URL} end"),
            f"Error for url='{BASE_URL}' and {BASE_URL} end",
        ),
        (
            ClientOSError(f"{APOSTROPHE_URL} - Invalid URL"),
            f"{BASE_URL} - Invalid URL",
        ),
        (
            ClientOSError(f"Bad URL('{APOSTROPHE_URL}')"),
            f"Bad URL('{BASE_URL}')",
        ),
        (
            ClientOSError(
                f"Error for url='{APOSTROPHE_URL}', end with URL('{APOSTROPHE_URL}').",
            ),
            f"Error for url='{BASE_URL}', end with URL('{BASE_URL}').",
        ),
        (
            ClientOSError(f'Error for url="{APOSTROPHE_URL}"'),
            f'Error for url="{BASE_URL}"',
        ),
        (ClientOSError(), "ClientOSError"),
        (
            ClientOSError(104, "Connection reset by peer"),
            "[Errno 104] Connection reset by peer",
        ),
        (
            ClientConnectorError(
                Mock(host="example.com", port=443, ssl=True),
                OSError(111, "Connection refused"),
            ),
            "Cannot connect to host example.com:443 ssl:default [Connection refused]",
        ),
        (ServerDisconnectedError(), "Server disconnected"),
        (ServerDisconnectedError(f"SECRETTOKEN {SECRET_URL}"), "Server disconnected"),
        (ClientError(f"Error for url='{SECRET_URL}' SECRETTOKEN"), "ClientError"),
        (ClientPayloadError("Bad chunk SECRETTOKEN"), "ClientPayloadError"),
        (
            InvalidUrlRedirectClientError(
                "http://[SECRETTOKEN/",
                "Not a URL",
            ),
            "InvalidUrlRedirectClientError",
        ),
        (TransferEncodingError("SECRETTOKEN"), "TransferEncodingError"),
        (BadStatusLine("SECRETTOKEN"), "BadStatusLine"),
    ],
)
def test_transport_error_text(
    client_error: ClientError | HttpProcessingError,
    expected_text: str,
) -> None:
    """Test that the transport error text has no query string and no response data."""
    error = TransportError(client_error)

    assert str(error) == expected_text
    for secret in (*SECRETS, "SECRETNAME"):
        assert secret not in str(error)
    assert_no_client_error(error, client_error)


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
    assert_no_client_error(error, client_error)


@pytest.mark.parametrize(
    ("headers", "retry_after", "expected_text"),
    [
        (
            {"Retry-After": "30"},
            30.0,
            "503, message='Service Unavailable', retry after 30 seconds",
        ),
        (
            {"retry-after": "0"},
            0.0,
            "503, message='Service Unavailable', retry after 0 seconds",
        ),
        (
            {"Retry-After": "Sun, 27 Dec 2026 12:01:30 GMT"},
            90.0,
            "503, message='Service Unavailable', retry after 90 seconds",
        ),
        (
            {"Retry-After": "Sun, 27 Dec 2026 12:01:30 -0000"},
            90.0,
            "503, message='Service Unavailable', retry after 90 seconds",
        ),
        (
            {"Retry-After": "Sun, 27 Dec 2026 11:00:00 GMT"},
            0.0,
            "503, message='Service Unavailable', retry after 0 seconds",
        ),
        ({"Retry-After": "soon"}, None, "503, message='Service Unavailable'"),
        ({"Retry-After": "-5"}, None, "503, message='Service Unavailable'"),
        ({"Retry-After": "9" * 400}, None, "503, message='Service Unavailable'"),
        ({"Retry-After": ""}, None, "503, message='Service Unavailable'"),
        ({}, None, "503, message='Service Unavailable'"),
        (None, None, "503, message='Service Unavailable'"),
    ],
)
def test_rate_limit_error(
    headers: dict[str, str] | None,
    retry_after: float | None,
    expected_text: str,
) -> None:
    """Test the retry after value and the text of the rate limit error."""
    url = URL(SECRET_URL)
    client_error = ClientResponseError(
        RequestInfo(url, "GET", CIMultiDictProxy(CIMultiDict()), url),
        (),
        status=503,
        message="Busy",
        headers=None if headers is None else CIMultiDictProxy(CIMultiDict(headers)),
    )

    with patch("aiortm.exceptions.datetime") as mock_datetime:
        mock_datetime.now.return_value = datetime(2026, 12, 27, 12, tzinfo=UTC)
        error = RateLimitError(client_error)

    assert error.retry_after == retry_after
    assert str(error) == expected_text
    assert error.status == 503
    assert_no_client_error(error, client_error)


def _create_response_error(status: int) -> ClientResponseError:
    """Return a client response error with secrets in the URL."""
    url = URL(SECRET_URL)
    return ClientResponseError(
        RequestInfo(url, "GET", CIMultiDictProxy(CIMultiDict()), url),
        (),
        status=status,
        message="Message",
        headers=CIMultiDictProxy(CIMultiDict({"Retry-After": "30"})),
    )


@pytest.mark.parametrize(
    "duplicate",
    [
        copy.copy,
        copy.deepcopy,
        lambda error: pickle.loads(pickle.dumps(error)),  # noqa: S301
    ],
    ids=["copy", "deepcopy", "pickle"],
)
@pytest.mark.parametrize(
    ("error", "expected_attributes"),
    [
        (TransportError(ClientError("Failed"), "extra"), {}),
        (TransportError(TransferEncodingError("SECRETTOKEN")), {}),
        (TransportTimeoutError(TimeoutError()), {}),
        (TransportResponseError(_create_response_error(500)), {"status": 500}),
        (TransportAuthError(_create_response_error(401)), {"status": 401}),
        (
            RateLimitError(_create_response_error(503)),
            {"status": 503, "retry_after": 30.0},
        ),
    ],
    ids=lambda value: type(value).__name__,
)
def test_duplicate_transport_error(
    error: TransportError,
    expected_attributes: dict[str, float],
    duplicate: Callable[[TransportError], TransportError],
) -> None:
    """Test that a transport error can be copied and pickled."""
    result = duplicate(error)

    assert result is not error
    assert type(result) is type(error)
    assert result.args == error.args
    assert str(result) == str(error)
    assert vars(result) == expected_attributes
