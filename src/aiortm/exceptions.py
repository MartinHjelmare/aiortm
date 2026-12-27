"""Provide exceptions raised by aiortm."""

from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
import re
from typing import Any

from aiohttp import ClientError, ClientResponseError

# Match a query string in a URL.
# yarl encodes a whitespace and a double quote in a query value,
# but not an apostrophe and not a parenthesis.
# Thus the match continues past an apostrophe and stops only before
# a whitespace, a double quote or the end of the text.
# An apostrophe, a closing parenthesis and one punctuation character
# just before that end are kept, because they close a quoted URL or a URL repr.
# Nothing of the query string can come after them. They can be the last
# characters of the last value, but call_api always puts api_sig (hex) last.
_QUERY_STRING_PATTERN = re.compile(r"\?[^\s\"]*?(?='?\)?[,.:;]?(?:[\s\"]|$))")


class AioRTMError(Exception):
    """Represent an exception raised by aiortm."""


def _safe_client_error_text(client_error: ClientError | TimeoutError) -> str:
    """Return a text for the client error without the request query string.

    The query string holds the API key, the auth token and the signature.
    """
    if isinstance(client_error, ClientResponseError):
        return f"{client_error.status}, message={client_error.message!r}"
    text = _QUERY_STRING_PATTERN.sub("", str(client_error))
    return text or type(client_error).__name__


def _parse_retry_after(value: str | None) -> float | None:
    """Return the number of seconds to wait from a Retry-After header value.

    The value is a number of seconds or an HTTP date.
    Return None if the value is missing or can't be parsed.
    """
    if value is None:
        return None
    try:
        if value.isdecimal():
            return float(int(value))
        retry_at = parsedate_to_datetime(value)
    except (OverflowError, ValueError):
        return None
    if retry_at.tzinfo is None:
        retry_at = retry_at.replace(tzinfo=UTC)
    return max(0.0, (retry_at - datetime.now(UTC)).total_seconds())


def _restore_transport_error[TransportErrorT: TransportError](
    error_type: type[TransportErrorT],
    args: tuple[Any, ...],
) -> TransportErrorT:
    """Return a transport error with the args, without a call of __init__."""
    error = error_type.__new__(error_type)
    error.args = args
    return error


class TransportError(AioRTMError):
    """Represent a transport error.

    The client_error argument is the original aiohttp exception,
    or the TimeoutError when the request timed out.
    The exception text is made from it, without the request query string.
    The original exception is not kept, because it can hold the request URL
    with the API key, the auth token and the signature.
    """

    def __init__(
        self,
        client_error: ClientError | TimeoutError,
        *args: Any,  # noqa: ANN401
    ) -> None:
        """Set up the instance."""
        super().__init__(_safe_client_error_text(client_error), *args)

    def __reduce__(self) -> tuple[Any, ...]:
        """Return the data for a copy or a pickle of the exception.

        The default calls the class with the args.
        That is not possible here, because the args have the text
        and not the original exception.
        """
        return _restore_transport_error, (type(self), self.args), self.__dict__


class TransportTimeoutError(TransportError, TimeoutError):
    """Represent a timeout of the request.

    It is also a TimeoutError.
    """

    def __init__(self, client_error: TimeoutError, *args: Any) -> None:  # noqa: ANN401
        """Set up the instance."""
        super().__init__(client_error, *args)


class ResponseError(AioRTMError):
    """Represent an error in the response to a request."""


class InvalidResponseError(ResponseError):
    """Represent a response that can't be parsed or has an unexpected shape."""


class AuthError(ResponseError):
    """Represent an authentication or authorization error."""


class APIResponseError(ResponseError):
    """Represent an error response from the API.

    The code and msg attributes are the error code and the error message
    of the API.
    """

    def __init__(self, code: int, msg: str, *args: Any) -> None:  # noqa: ANN401
        """Set up the instance."""
        super().__init__(msg, *args)
        self.code = code
        self.msg = msg


class TransportResponseError(TransportError, ResponseError):
    """Represent a response with an HTTP error status.

    The status attribute is the HTTP status of the response.
    """

    def __init__(self, client_error: ClientResponseError, *args: Any) -> None:  # noqa: ANN401
        """Set up the instance."""
        super().__init__(client_error, *args)
        self.status: int = client_error.status


class RateLimitError(TransportResponseError):
    """Represent a request that was rejected for the rate limit.

    The API allows an average of 1 request per second
    for each IP address and API key.
    It responds with the HTTP status 503 when a client is above the limit.
    A 503 can also mean that the service is unavailable for another reason.
    The HTTP status 429 also raises this exception.

    The request is not retried.
    The retry_after attribute is the number of seconds to wait before a retry,
    or None when the response has no valid Retry-After header.
    """

    def __init__(self, client_error: ClientResponseError, *args: Any) -> None:  # noqa: ANN401
        """Set up the instance."""
        super().__init__(client_error, *args)
        headers = client_error.headers
        self.retry_after = _parse_retry_after(
            headers.get("Retry-After") if headers is not None else None,
        )

    def __str__(self) -> str:
        """Return the text of the exception."""
        text = super().__str__()
        if self.retry_after is None:
            return text
        return f"{text}, retry after {self.retry_after:.0f} seconds"


class APIAuthError(APIResponseError, AuthError):
    """Represent a failed authentication from the API."""


class TransportAuthError(TransportResponseError, AuthError):
    """Represent a failed authentication from the transport."""
