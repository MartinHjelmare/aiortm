"""Provide exceptions raised by aiortm."""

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


class TransportError(AioRTMError):
    """Represent a transport error.

    The client_error attribute is the original aiohttp exception,
    or the TimeoutError when the request timed out.
    It can hold the request URL with the API key, the auth token and the signature.
    """

    def __init__(
        self,
        client_error: ClientError | TimeoutError,
        *args: Any,  # noqa: ANN401
    ) -> None:
        """Set up the instance."""
        super().__init__(_safe_client_error_text(client_error), *args)
        self.client_error = client_error


class TransportTimeoutError(TransportError, TimeoutError):
    """Represent a timeout of the request.

    It is also a TimeoutError.
    The client_error attribute is the original TimeoutError.
    """

    client_error: TimeoutError

    def __init__(self, client_error: TimeoutError, *args: Any) -> None:  # noqa: ANN401
        """Set up the instance."""
        super().__init__(client_error, *args)
        self.client_error = client_error


class ResponseError(AioRTMError):
    """Represent a bad response."""


class InvalidResponseError(ResponseError):
    """Represent a response that can't be parsed or has an unexpected shape."""


class AuthError(ResponseError):
    """Represent a bad response."""


class APIResponseError(ResponseError):
    """Represent a bad response."""

    def __init__(self, code: int, msg: str, *args: Any) -> None:  # noqa: ANN401
        """Set up the instance."""
        super().__init__(msg, *args)
        self.code = code
        self.msg = msg


class TransportResponseError(TransportError, ResponseError):
    """Represent a bad response."""

    client_error: ClientResponseError

    def __init__(self, client_error: ClientResponseError, *args: Any) -> None:  # noqa: ANN401
        """Set up the instance."""
        super().__init__(client_error, *args)
        self.client_error = client_error


class APIAuthError(APIResponseError, AuthError):
    """Represent a failed authentication from the API."""


class TransportAuthError(TransportResponseError, AuthError):
    """Represent a failed authentication from the transport."""
