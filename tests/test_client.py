"""Test the client module."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import logging
import traceback
from typing import Any

from aiohttp import ClientError, ClientResponseError, ClientSession, ClientTimeout
from aiointercept import CallbackResult, aiointercept
import pytest
from yarl import URL

from aiortm.client import AioRTMClient, Auth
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
    """Test that call_api adds the API key, unless the caller passes api_key."""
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
    assert err.value.client_error.status == 500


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
    assert err.value.client_error.status == status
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
    ("response_kwargs", "expected_exception", "expected_client_error", "expected_text"),
    [
        ({"status": 502}, TransportResponseError, ClientResponseError, "502"),
        ({"status": 401}, TransportAuthError, ClientResponseError, "401"),
        ({"exception": True}, TransportError, ClientError, ""),
    ],
)
async def test_call_api_transport_error_text_has_no_secrets(
    client: AioRTMClient,
    mock_response: aiointercept,
    generate_url: Callable[..., str],
    response_kwargs: dict[str, Any],
    expected_exception: type[TransportError],
    expected_client_error: type[ClientError],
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
    assert expected_text in error_text
    assert isinstance(err.value.client_error, expected_client_error)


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
    assert isinstance(err.value.client_error, TimeoutError)
    assert str(err.value) == type(err.value.client_error).__name__
    assert "test-token" not in str(err.value)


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
