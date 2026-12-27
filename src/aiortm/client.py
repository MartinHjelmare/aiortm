"""Provide a client for aiortm."""

from __future__ import annotations

import hashlib
from http import HTTPStatus
import json
import logging
from typing import Any

from aiohttp import (
    ClientError,
    ClientResponse,
    ClientResponseError,
    ClientSession,
    ClientTimeout,
)
from aiohttp.http_exceptions import HttpProcessingError
from yarl import URL

from .exceptions import (
    AioRTMError,
    APIAuthError,
    APIResponseError,
    InvalidResponseError,
    RateLimitError,
    TransportAuthError,
    TransportError,
    TransportResponseError,
    TransportTimeoutError,
)
from .model import RTM
from .model.auth import AuthResponse, AuthRootResponse
from .model.response import BaseErrorResponse, parse_response

AUTH_URL = "https://www.rememberthemilk.com/services/auth/"
REST_URL = "https://api.rememberthemilk.com/services/rest/"
_LOGGER = logging.getLogger(__package__)

# The RTM API error codes for a failed authentication.
_ERROR_CODE_LOGIN_FAILED = 98
_ERROR_CODE_NOT_LOGGED_IN = 99
_ERROR_CODE_INVALID_API_KEY = 100
_AUTH_ERROR_CODES = frozenset(
    {
        _ERROR_CODE_LOGIN_FAILED,
        _ERROR_CODE_NOT_LOGGED_IN,
        _ERROR_CODE_INVALID_API_KEY,
    },
)


class Auth:
    """Represent the authentication manager."""

    def __init__(
        self,
        client_session: ClientSession,
        api_key: str,
        shared_secret: str,
        auth_token: str | None = None,
        permission: str = "delete",
        *,
        timeout: ClientTimeout | None = None,
    ) -> None:
        """Set up the auth manager.

        The timeout is used for each request when it is set.
        Otherwise the timeout of the client session is used.
        The timeout replaces the timeout of the client session.
        The two are not merged.
        """
        self._client_session = client_session
        self._timeout = timeout
        self.auth_token = auth_token
        self.permission = permission
        self.api_key = api_key
        self._shared_secret = shared_secret

    async def request(self, url: str, **kwargs: Any) -> ClientResponse:  # noqa: ANN401
        """Make a request."""
        if self._timeout is not None:
            kwargs.setdefault("timeout", self._timeout)
        return await self._client_session.get(url, **kwargs)

    async def authenticate_desktop(self) -> tuple[str, str]:
        """Authenticate as a desktop application."""
        data = await self.call_api("rtm.auth.getFrob")
        frob = _get_response_value(data, "frob", str)
        url = self.generate_authorize_url(
            api_key=self.api_key,
            perms=self.permission,
            frob=frob,
        )
        return url, frob

    def generate_authorize_url(self, api_key: str, perms: str, frob: str) -> str:
        """Generate a URL for authorization."""
        params = {
            "api_key": api_key,
            "perms": perms,
            "frob": frob,
        }
        all_params = params | {"api_sig": self._sign_request(params)}
        return str(URL(AUTH_URL).with_query(all_params))

    async def get_token(self, frob: str) -> AuthResponse:
        """Fetch the authentication token with the frob."""
        data = await self.call_api("rtm.auth.getToken", frob=frob)
        auth_response = parse_response(AuthRootResponse, data).auth
        self.auth_token = auth_response.token
        return auth_response

    async def check_token(self) -> AuthResponse:
        """Check if auth token is valid.

        Will raise APIAuthError if the token is invalid.
        """
        data = await self.call_api_auth("rtm.auth.checkToken")
        return parse_response(AuthRootResponse, data).auth

    async def call_api_auth(self, api_method: str, **params: Any) -> dict[str, Any]:  # noqa: ANN401
        """Call an api method that requires authentication."""
        if self.auth_token is None:
            raise RuntimeError("Missing authentication token.")
        all_params = {"auth_token": self.auth_token} | params
        return await self.call_api(api_method, **all_params)

    async def call_api(self, api_method: str, **params: Any) -> dict[str, Any]:  # noqa: ANN401
        """Call an api method.

        The API key of the instance is sent by default.
        An api_key argument replaces it.
        A parameter with the value None is not sent.
        """
        all_params = {"method": api_method, "api_key": self.api_key} | params
        # Remove empty values.
        all_params = {
            key: value for key, value in all_params.items() if value is not None
        } | {"format": "json"}
        all_params |= {"api_sig": self._sign_request(all_params)}
        error: AioRTMError | None = None
        # Raise after the except block, so that the original exception
        # is not the context of the raised exception.
        # The raised exception keeps no reference to it in its attributes,
        # its args, its cause or its context.
        # The frames of its traceback still have the request parameters,
        # and after a malformed body also the response with that body.
        # The aiohttp exception has the request URL, with the API key,
        # the auth token and the signature in the query string.
        # It can also have raw bytes of a malformed response,
        # for example the response body with the auth token.
        # The UnicodeDecodeError has the response body, with the auth token
        # in an auth response.
        try:
            response = await self.request(REST_URL, params=all_params)
            response.raise_for_status()
            response_text = await response.text()
        except ClientResponseError as err:
            error = _create_transport_response_error(err)
        # aiohttp timeout errors are both a ClientError and a TimeoutError.
        except TimeoutError as err:
            error = TransportTimeoutError(err)
        except ClientError as err:
            error = TransportError(err)
        # The read of the body can raise a parser exception of aiohttp,
        # which is not a ClientError. Seen with the Python parser of aiohttp.
        # The C parser gives a timeout for the same response.
        except HttpProcessingError as err:
            error = TransportError(err)
        except UnicodeDecodeError:
            error = InvalidResponseError("The response can't be decoded")
        if error is not None:
            try:
                raise error
            finally:
                # Break the cycle from the traceback frame to the error.
                del error

        if "rtm.auth" not in api_method and _LOGGER.isEnabledFor(logging.DEBUG):
            _LOGGER.debug(
                "Response text: %s",
                response_text.replace(self.api_key, "API_KEY"),
            )

        data = _parse_response_text(response_text)

        if data["stat"] == "fail":
            error_response = parse_response(BaseErrorResponse, data)
            code = error_response.err.code
            if code in _AUTH_ERROR_CODES:
                raise APIAuthError(code, error_response.err.msg)
            raise APIResponseError(code, error_response.err.msg)
        return data

    def _sign_request(self, params: dict[str, Any]) -> str:
        """Return the string representing the signed request."""
        sorted_params = {key: params[key] for key in sorted(params)}
        param_string = "".join(
            f"{key}{val}" for key, val in sorted_params.items() if val is not None
        )
        data = f"{self._shared_secret}{param_string}".encode()
        return hashlib.md5(data, usedforsecurity=False).hexdigest()


def _create_transport_response_error(
    client_error: ClientResponseError,
) -> TransportResponseError:
    """Return the exception that matches the HTTP status of the client error."""
    if client_error.status in (HTTPStatus.FORBIDDEN, HTTPStatus.UNAUTHORIZED):
        return TransportAuthError(client_error)
    if client_error.status in (
        HTTPStatus.TOO_MANY_REQUESTS,
        HTTPStatus.SERVICE_UNAVAILABLE,
    ):
        return RateLimitError(client_error)
    return TransportResponseError(client_error)


def _parse_response_text(response_text: str) -> dict[str, Any]:
    """Return the rsp object of the response text.

    Raise InvalidResponseError if the response text can't be parsed.
    Do not put the response text in the exception text,
    because it can hold the auth token.
    """
    # API doesn't return a JSON encoded response.
    # It's text/javascript mimetype but with a JSON string in the text.
    # Raise after the except block, so that the JSONDecodeError,
    # which has the response text, is not the context of the raised exception.
    valid_json = True
    try:
        response_data = json.loads(response_text)
    except ValueError:
        valid_json = False
    if not valid_json:
        raise InvalidResponseError("The response is not valid JSON")

    data = response_data.get("rsp") if isinstance(response_data, dict) else None
    if not isinstance(data, dict):
        raise InvalidResponseError("The response has no rsp object")

    if data.get("stat") not in ("ok", "fail"):
        raise InvalidResponseError("The response has no valid stat value")

    return data


def _get_response_value[ValueT](
    data: dict[str, Any],
    key: str,
    value_type: type[ValueT],
) -> ValueT:
    """Return the value of the key in the response data.

    Raise InvalidResponseError if the value is missing or has the wrong type.
    Do not put the value in the exception text,
    because it can hold the auth token.
    """
    value = data.get(key)
    if not isinstance(value, value_type):
        raise InvalidResponseError(f"The response has no valid {key} value")
    return value


class AioRTMClient:
    """Represent the aiortm client."""

    def __init__(
        self,
        auth: Auth,
    ) -> None:
        """Set up the client instance."""
        self.rtm = RTM(auth)
