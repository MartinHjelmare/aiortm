"""Test the client module."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import logging
import traceback
from typing import Any
from unittest.mock import patch

import aiohttp
from aiohttp import (
    ClientError,
    ClientOSError,
    ClientSession,
    ClientTimeout,
    ServerTimeoutError,
)
import aiohttp.client_proto
from aiohttp.http_exceptions import TransferEncodingError
import aiohttp.http_parser
from aiointercept import CallbackResult, aiointercept
import pytest
from yarl import URL

from aiortm.client import REST_URL, AioRTMClient, Auth
from aiortm.exceptions import (
    AioRTMError,
    APIAuthError,
    InvalidResponseError,
    RateLimitError,
    TransportAuthError,
    TransportError,
    TransportResponseError,
    TransportTimeoutError,
)
from aiortm.model.auth import AuthResponse, AuthUserResponse

from .util import load_fixture

SECRETS = ("test-api-key", "test-token")


@pytest.fixture(name="not_logged_in", scope="module")
def not_logged_in_fixture() -> str:
    """Return a fail response with error code 99."""
    return load_fixture("auth/not_logged_in_bad_permission.json")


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


async def test_authenticate_desktop(
    client: AioRTMClient,
    mock_response: aiointercept,
    get_frob: str,
    generate_url: Callable[..., str],
) -> None:
    """Test the authenticate desktop method."""
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            method="rtm.auth.getFrob",
        ),
        body=get_frob,
    )

    url, frob = await client.rtm.api.authenticate_desktop()

    assert url == (
        "https://www.rememberthemilk.com/services/auth/?"
        "api_key=test-api-key&perms=delete&frob=test-frob"
        "&api_sig=9d28d5a58ff2efc3fed277a58c3ce818"
    )
    assert frob == "test-frob"


async def test_get_token(
    client: AioRTMClient,
    mock_response: aiointercept,
    get_token: str,
    generate_url: Callable[..., str],
) -> None:
    """Test the get_token method."""
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            frob="test-frob",
            method="rtm.auth.getToken",
        ),
        body=get_token,
    )

    result = await client.rtm.api.get_token("test-frob")

    assert result == AuthResponse(
        token="test-token",
        perms="delete",
        user=AuthUserResponse(
            id="1234567",
            username="johnsmith",
            fullname="John Smith",
        ),
    )
    assert "test-token" not in repr(result)


@pytest.mark.parametrize(
    ("params", "expected_params"),
    [
        ({}, {"api_key": "test-api-key"}),
        ({"api_key": "other-api-key"}, {"api_key": "other-api-key"}),
    ],
)
async def test_call_api_api_key(
    client: AioRTMClient,
    mock_response: aiointercept,
    get_frob: str,
    generate_url: Callable[..., str],
    params: dict[str, Any],
    expected_params: dict[str, Any],
) -> None:
    """Test that call_api sends the API key and that api_key replaces it."""
    mock_response.get(
        generate_url(method="rtm.auth.getFrob", **expected_params),
        body=get_frob,
    )

    result = await client.rtm.api.call_api("rtm.auth.getFrob", **params)

    assert result["frob"] == "test-frob"


async def test_call_api_transport_response_error(
    client: AioRTMClient,
    mock_response: aiointercept,
    generate_url: Callable[..., str],
) -> None:
    """Test that TransportResponseError is raised for HTTP error responses."""
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            auth_token="test-token",
            method="rtm.auth.checkToken",
        ),
        status=500,
    )

    with pytest.raises(TransportResponseError) as err:
        await client.rtm.api.check_token()

    assert not isinstance(err.value, RateLimitError)
    assert err.value.status == 500


@pytest.mark.parametrize("status", [429, 503])
@pytest.mark.parametrize(
    ("headers", "retry_after"),
    [({"Retry-After": "30"}, 30.0), ({}, None)],
)
async def test_call_api_rate_limit_error(
    client: AioRTMClient,
    mock_response: aiointercept,
    generate_url: Callable[..., str],
    status: int,
    headers: dict[str, str],
    retry_after: float | None,
) -> None:
    """Test that RateLimitError is raised for 429/503 HTTP responses."""
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            auth_token="test-token",
            method="rtm.auth.checkToken",
        ),
        status=status,
        headers=headers,
    )

    with pytest.raises(RateLimitError) as err:
        await client.rtm.api.check_token()

    assert isinstance(err.value, TransportResponseError)
    assert err.value.status == status
    assert err.value.retry_after == retry_after


@pytest.mark.parametrize("status", [401, 403])
async def test_call_api_transport_auth_error(
    client: AioRTMClient,
    mock_response: aiointercept,
    generate_url: Callable[..., str],
    status: int,
) -> None:
    """Test that TransportAuthError is raised for 401/403 HTTP responses."""
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            auth_token="test-token",
            method="rtm.auth.checkToken",
        ),
        status=status,
    )

    with pytest.raises(TransportAuthError):
        await client.rtm.api.check_token()


async def test_call_api_auth_error(
    client: AioRTMClient,
    mock_response: aiointercept,
    not_logged_in: str,
    generate_url: Callable[..., str],
) -> None:
    """Test that APIAuthError is raised for API auth error responses."""
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            auth_token="test-token",
            method="rtm.auth.checkToken",
        ),
        body=not_logged_in,
    )

    with pytest.raises(APIAuthError) as err:
        await client.rtm.api.check_token()

    assert err.value.code == 99


async def test_call_api_transport_connection_error(
    client: AioRTMClient,
    mock_response: aiointercept,
    generate_url: Callable[..., str],
) -> None:
    """Test that TransportError is raised for connection errors."""
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            auth_token="test-token",
            method="rtm.auth.checkToken",
        ),
        exception=True,
    )

    with pytest.raises(TransportError):
        await client.rtm.api.check_token()


@pytest.mark.parametrize(
    ("response_kwargs", "expected_exception", "expected_text"),
    [
        ({"status": 502}, TransportResponseError, "502, message='Bad Gateway'"),
        ({"status": 401}, TransportAuthError, "401, message='Unauthorized'"),
        ({"exception": True}, TransportError, "Server disconnected"),
    ],
)
async def test_call_api_transport_error_text_has_no_secrets(
    client: AioRTMClient,
    mock_response: aiointercept,
    generate_url: Callable[..., str],
    response_kwargs: dict[str, Any],
    expected_exception: type[TransportError],
    expected_text: str,
) -> None:
    """Test that the transport error text has no API key, auth token or signature."""
    url = generate_url(
        api_key="test-api-key",
        auth_token="test-token",
        method="rtm.auth.checkToken",
    )
    api_sig = URL(url).query["api_sig"]
    mock_response.get(url, **response_kwargs)

    with pytest.raises(expected_exception) as err:
        await client.rtm.api.check_token()

    error_text = str(err.value)
    traceback_text = "".join(traceback.format_exception(err.value))
    for secret in (*SECRETS, api_sig):
        assert secret not in error_text
        assert secret not in traceback_text
    assert error_text == expected_text


def assert_no_kept_exception(
    error: BaseException,
    secrets: tuple[str, ...],
) -> None:
    """Assert that the error keeps no other exception and no secret.

    Check the attributes, the args, the cause and the context.
    The frames of the traceback are not checked.
    """
    assert error.__cause__ is None
    assert error.__context__ is None
    texts = [str(error), repr(error), repr(error.args), repr(vars(error))]
    for value in vars(error).values():
        assert not isinstance(value, BaseException)
    for secret in secrets:
        for text in texts:
            assert secret not in text


@pytest.mark.parametrize(
    ("response_kwargs", "expected_exception", "expected_text"),
    [
        (
            {"status": 500},
            TransportResponseError,
            "500, message='Internal Server Error'",
        ),
        ({"status": 429}, RateLimitError, "429, message='Too Many Requests'"),
        ({"status": 503}, RateLimitError, "503, message='Service Unavailable'"),
        ({"status": 401}, TransportAuthError, "401, message='Unauthorized'"),
        ({"status": 403}, TransportAuthError, "403, message='Forbidden'"),
        ({"exception": True}, TransportError, "Server disconnected"),
        (
            {
                "body": b"\xfftest-token",
                "headers": {"Content-Type": "text/javascript; charset=utf-8"},
                "content_type": None,
            },
            InvalidResponseError,
            "The response can't be decoded",
        ),
        (
            {"body": "not json test-token"},
            InvalidResponseError,
            "The response is not valid JSON",
        ),
    ],
)
async def test_call_api_error_has_no_original_exception(
    client: AioRTMClient,
    mock_response: aiointercept,
    generate_url: Callable[..., str],
    response_kwargs: dict[str, Any],
    expected_exception: type[AioRTMError],
    expected_text: str,
) -> None:
    """Test that a failed request raises an error without the original exception.

    The original exception can hold the request URL with the secrets,
    or the response body with the auth token.
    """
    url = generate_url(
        api_key="test-api-key",
        auth_token="test-token",
        method="rtm.auth.checkToken",
    )
    api_sig = URL(url).query["api_sig"]
    mock_response.get(url, **response_kwargs)

    with pytest.raises(expected_exception) as err:
        await client.rtm.api.check_token()

    assert str(err.value) == expected_text
    if "status" in response_kwargs:
        assert isinstance(err.value, TransportResponseError)
        assert err.value.status == response_kwargs["status"]
    assert_no_kept_exception(err.value, (*SECRETS, api_sig))
    assert not hasattr(err.value, "client_error")


@pytest.mark.parametrize(
    ("error_type", "error_text", "expected_exception", "expected_text"),
    [
        (
            ClientOSError,
            "Error for url='{url}'",
            TransportError,
            f"Error for url='{REST_URL}'",
        ),
        (ClientError, "Error for url='{url}'", TransportError, "ClientError"),
        (
            TransferEncodingError,
            "{url} test-token",
            TransportError,
            "TransferEncodingError",
        ),
        (
            ServerTimeoutError,
            "Timeout for url='{url}'",
            TransportTimeoutError,
            f"Timeout for url='{REST_URL}'",
        ),
        (TimeoutError, "{url}", TransportTimeoutError, REST_URL),
    ],
)
async def test_call_api_request_error_has_no_original_exception(
    client: AioRTMClient,
    generate_url: Callable[..., str],
    error_type: type[Exception],
    error_text: str,
    expected_exception: type[TransportError],
    expected_text: str,
) -> None:
    """Test that a request error with the URL in its text is not kept."""
    url = generate_url(
        api_key="test-api-key",
        auth_token="test-token",
        method="rtm.auth.checkToken",
    )
    api_sig = URL(url).query["api_sig"]
    raised_error = error_type(error_text.format(url=url))

    with (
        patch.object(client.rtm.api, "request", side_effect=raised_error),
        pytest.raises(expected_exception) as err,
    ):
        await client.rtm.api.check_token()

    assert str(err.value) == expected_text
    assert_no_kept_exception(err.value, (*SECRETS, api_sig))


async def test_check_token(
    client: AioRTMClient,
    mock_response: aiointercept,
    check_token: str,
    generate_url: Callable[..., str],
) -> None:
    """Test the check_token method."""
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            auth_token="test-token",
            method="rtm.auth.checkToken",
        ),
        body=check_token,
    )

    result = await client.rtm.api.check_token()

    assert result == AuthResponse(
        token="test-token",
        perms="delete",
        user=AuthUserResponse(
            id="1234567",
            username="johnsmith",
            fullname="John Smith",
        ),
    )
    assert "test-token" not in repr(result)


@pytest.mark.parametrize(
    ("body", "expected_text"),
    [
        ("not json test-token", "The response is not valid JSON"),
        ("[]", "The response has no rsp object"),
        ('{"other": {"stat": "ok"}}', "The response has no rsp object"),
        ('{"rsp": "test-token"}', "The response has no rsp object"),
        ('{"rsp": {"auth": "test-token"}}', "The response has no valid stat value"),
        ('{"rsp": {"stat": "other"}}', "The response has no valid stat value"),
        (
            '{"rsp": {"stat": "fail", "auth": "test-token"}}',
            "Invalid response for BaseErrorResponse",
        ),
        (
            '{"rsp": {"stat": "fail", "err": {"code": "abc", "msg": "x"}}}',
            "Invalid response for BaseErrorResponse",
        ),
    ],
)
async def test_call_api_invalid_response(
    client: AioRTMClient,
    mock_response: aiointercept,
    generate_url: Callable[..., str],
    body: str,
    expected_text: str,
) -> None:
    """Test that InvalidResponseError is raised for a response that can't be parsed."""
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            auth_token="test-token",
            method="rtm.auth.checkToken",
        ),
        body=body,
    )

    with pytest.raises(InvalidResponseError) as err:
        await client.rtm.api.check_token()

    assert isinstance(err.value, AioRTMError)
    assert str(err.value) == expected_text
    traceback_text = "".join(traceback.format_exception(err.value))
    for secret in SECRETS:
        assert secret not in str(err.value)
        assert secret not in traceback_text


async def test_call_api_response_not_decoded(
    client: AioRTMClient,
    mock_response: aiointercept,
    generate_url: Callable[..., str],
) -> None:
    """Test that InvalidResponseError is raised for a body that can't be decoded."""
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            auth_token="test-token",
            method="rtm.auth.checkToken",
        ),
        body=b"\xff\xfe{",
        headers={"Content-Type": "text/javascript; charset=utf-8"},
        content_type=None,
    )

    with pytest.raises(InvalidResponseError) as err:
        await client.rtm.api.check_token()

    assert str(err.value) == "The response can't be decoded"


@pytest.mark.parametrize(
    ("method", "params", "body", "expected_text"),
    [
        (
            "rtm.auth.getFrob",
            {},
            '{"rsp": {"stat": "ok"}}',
            "The response has no valid frob value",
        ),
        (
            "rtm.auth.getToken",
            {"frob": "test-frob"},
            '{"rsp": {"stat": "ok", "auth": "test-token"}}',
            "Invalid response for AuthRootResponse",
        ),
        (
            "rtm.auth.getToken",
            {"frob": "test-frob"},
            '{"rsp": {"stat": "ok", "auth": {"token": "test-token", "perms": "d"}}}',
            "Invalid response for AuthRootResponse",
        ),
        (
            "rtm.auth.getToken",
            {"frob": "test-frob"},
            (
                '{"rsp": {"stat": "ok", "auth": {"token": null, "perms": "delete", '
                '"user": {"id": "1", "username": "u", "fullname": "U"}}}}'
            ),
            "Invalid response for AuthRootResponse",
        ),
        (
            "rtm.auth.getToken",
            {"frob": "test-frob"},
            (
                '{"rsp": {"stat": "ok", "auth": {"token": 1234, "perms": "delete", '
                '"user": {"id": "1", "username": "u", "fullname": "U"}}}}'
            ),
            "Invalid response for AuthRootResponse",
        ),
        (
            "rtm.auth.getToken",
            {"frob": "test-frob"},
            (
                '{"rsp": {"stat": "ok", "auth": {"token": "", "perms": "delete", '
                '"user": {"id": "1", "username": "u", "fullname": "U"}}}}'
            ),
            "Invalid response for AuthRootResponse",
        ),
        (
            "rtm.auth.checkToken",
            {"auth_token": "test-token"},
            '{"rsp": {"stat": "ok"}}',
            "Invalid response for AuthRootResponse",
        ),
    ],
)
async def test_auth_invalid_response(
    client: AioRTMClient,
    mock_response: aiointercept,
    generate_url: Callable[..., str],
    method: str,
    params: dict[str, str],
    body: str,
    expected_text: str,
) -> None:
    """Test that InvalidResponseError is raised for an auth response without data."""
    mock_response.get(
        generate_url(api_key="test-api-key", method=method, **params),
        body=body,
    )
    auth = client.rtm.api
    auth_calls = {
        "rtm.auth.getFrob": auth.authenticate_desktop,
        "rtm.auth.getToken": lambda: auth.get_token("test-frob"),
        "rtm.auth.checkToken": auth.check_token,
    }

    with pytest.raises(InvalidResponseError) as err:
        await auth_calls[method]()

    assert str(err.value) == expected_text
    assert err.value.__cause__ is None
    assert err.value.__context__ is None


async def test_call_api_timeout(
    session: ClientSession,
    mock_response: aiointercept,
    generate_url: Callable[..., str],
) -> None:
    """Test that the timeout reaches the session and raises TransportTimeoutError."""
    client = AioRTMClient(
        Auth(
            client_session=session,
            api_key="test-api-key",
            shared_secret="test-shared-secret",
            auth_token="test-token",
            timeout=ClientTimeout(total=0.01),
        ),
    )
    release = asyncio.Event()

    async def slow_response(*_: Any, **__: Any) -> CallbackResult:  # noqa: ANN401
        await release.wait()
        return CallbackResult(body="{}")

    mock_response.get(
        generate_url(
            api_key="test-api-key",
            auth_token="test-token",
            method="rtm.auth.checkToken",
        ),
        callback=slow_response,
    )

    try:
        with pytest.raises(TransportTimeoutError) as err:
            await client.rtm.api.check_token()
    finally:
        release.set()

    assert isinstance(err.value, TimeoutError)
    assert str(err.value) == "TimeoutError"
    assert_no_kept_exception(err.value, SECRETS)


async def test_request_timeout_of_caller(
    session: ClientSession,
    mock_response: aiointercept,
) -> None:
    """Test that a timeout from the caller of Auth.request replaces the Auth timeout."""
    auth = Auth(
        client_session=session,
        api_key="test-api-key",
        shared_secret="test-shared-secret",
        timeout=ClientTimeout(total=0.01),
    )

    async def slow_response(*_: Any, **__: Any) -> CallbackResult:  # noqa: ANN401
        await asyncio.sleep(0.1)
        return CallbackResult(body="ok")

    url = "https://api.rememberthemilk.com/services/rest/"
    mock_response.get(url, callback=slow_response)

    response = await auth.request(url, timeout=ClientTimeout(total=10))

    assert response.status == 200


async def test_request_with_headers(
    client: AioRTMClient,
    mock_response: aiointercept,
) -> None:
    """Test that Auth.request passes the headers of the caller to the session."""
    received_headers: dict[str, str] = {}

    def capture_headers(*_: Any, headers: Any, **__: Any) -> CallbackResult:  # noqa: ANN401
        received_headers.update(headers)
        return CallbackResult(body="ok")

    url = "https://api.rememberthemilk.com/services/rest/"
    mock_response.get(url, callback=capture_headers)

    response = await client.rtm.api.request(url, headers={"X-Test": "value"})

    assert response.status == 200
    assert received_headers["X-Test"] == "value"


@pytest.mark.parametrize(
    ("level", "logged"),
    [
        (logging.DEBUG, True),
        (logging.INFO, False),
    ],
)
async def test_call_api_response_log(
    client: AioRTMClient,
    mock_response: aiointercept,
    generate_url: Callable[..., str],
    caplog: pytest.LogCaptureFixture,
    timelines_create: str,
    level: int,
    *,
    logged: bool,
) -> None:
    """Test that the response is logged only at debug level, without the API key."""
    caplog.set_level(level, logger="aiortm")
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            auth_token="test-token",
            method="rtm.test",
        ),
        body=timelines_create.replace(
            '"stat"',
            '"key": "test-api-key", "stat"',
            1,
        ),
    )

    await client.rtm.api.call_api_auth("rtm.test")

    messages = [
        record.getMessage() for record in caplog.records if record.name == "aiortm"
    ]
    assert bool(messages) is logged
    assert all("test-api-key" not in message for message in messages)
    if logged:
        assert '"key": "API_KEY"' in messages[0]


async def test_call_api_malformed_response_has_no_response_data(
    session: ClientSession,
) -> None:
    """Test that the error text of a malformed response has no response data.

    aiohttp quotes the raw bytes of a malformed response in its exception.
    Here the server sends the auth response body in place of a chunk size.
    """
    body = b'{"rsp":{"stat":"ok","auth":{"token":"secret-token"}}}'

    async def handle_request(
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        """Send a response with a body that is not a valid chunk."""
        await reader.readuntil(b"\r\n\r\n")
        writer.write(
            b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n" + body + b"\r\n",
        )
        await writer.drain()
        writer.close()

    server = await asyncio.start_server(handle_request, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    auth = Auth(
        client_session=session,
        api_key="test-api-key",
        shared_secret="test-shared-secret",
        auth_token="test-token",
        timeout=ClientTimeout(total=5),
    )

    async with server:
        with (
            patch("aiortm.client.REST_URL", f"http://127.0.0.1:{port}/"),
            pytest.raises(TransportResponseError) as err,
        ):
            await auth.check_token()

    assert str(err.value) == "400, message='Invalid HTTP response'"
    assert err.value.status == 400
    traceback_text = "".join(traceback.format_exception(err.value))
    assert "secret-token" not in traceback_text
    assert_no_kept_exception(err.value, (*SECRETS, "secret-token"))


async def test_call_api_malformed_body_has_no_response_data(
    session: ClientSession,
) -> None:
    """Test that the error of a malformed body after the headers has no data.

    The Python parser of aiohttp raises a parser exception from the read
    of the body. The C parser waits for more data until the timeout,
    thus the test uses the Python parser.
    """
    body = b'{"rsp":{"stat":"ok","auth":{"token":"secret-token"}}}'

    async def handle_request(
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        """Send the headers, then a body that is not a valid chunk."""
        await reader.readuntil(b"\r\n\r\n")
        writer.write(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n")
        await writer.drain()
        # Wait, so that the client reads the headers before the body.
        await asyncio.sleep(0.05)
        writer.write(body + b"\r\n")
        await writer.drain()
        await reader.read()
        writer.close()

    server = await asyncio.start_server(handle_request, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    auth = Auth(
        client_session=session,
        api_key="test-api-key",
        shared_secret="test-shared-secret",
        auth_token="test-token",
        timeout=ClientTimeout(total=5),
    )

    async with server:
        with (
            patch.object(
                aiohttp.client_proto,
                "HttpResponseParser",
                aiohttp.http_parser.HttpResponseParserPy,
            ),
            patch("aiortm.client.REST_URL", f"http://127.0.0.1:{port}/"),
            pytest.raises(TransportError) as err,
        ):
            await auth.check_token()

    assert type(err.value) is TransportError
    assert str(err.value) == "TransferEncodingError"
    traceback_text = "".join(traceback.format_exception(err.value))
    assert "secret-token" not in traceback_text
    assert_no_kept_exception(err.value, (*SECRETS, "secret-token"))
