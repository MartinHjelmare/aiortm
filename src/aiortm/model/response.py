"""Provide a base response model."""

from dataclasses import dataclass
import logging
import sys
from typing import Any, Generic, Literal, TypeVar

from mashumaro.exceptions import InvalidFieldValue, MissingField
from mashumaro.mixins.json import DataClassJSONMixin

from aiortm.exceptions import InvalidResponseError

_LOGGER = logging.getLogger(__package__)
# The maximum number of exceptions of a chain in the debug log.
# It also stops the walk of a chain with a cycle.
_MAX_CHAIN_LENGTH = 10

StatT = TypeVar("StatT", bound=Literal["ok", "fail"], default=Literal["ok", "fail"])


@dataclass
class BaseResponse(DataClassJSONMixin, Generic[StatT]):
    """Represent a base response."""

    stat: StatT


@dataclass
class ErrorResponse(DataClassJSONMixin):
    """Represent the error response."""

    code: int
    msg: str


@dataclass
class BaseErrorResponse(BaseResponse[Literal["fail"]]):
    """Represent a base error response."""

    err: ErrorResponse


@dataclass
class TransactionResponse(DataClassJSONMixin):
    """Represent a transaction response."""

    id: int
    undoable: int


def parse_response[ResponseT: DataClassJSONMixin](
    response_type: type[ResponseT],
    data: dict[str, Any],
) -> ResponseT:
    """Parse the response data into the response type.

    Raise InvalidResponseError if the data does not have the expected shape.
    Do not chain the mashumaro exception: it holds the invalid field value.
    A task value can hold the API key, for example in the task source.
    The debug log gets only the details that are safe: see _safe_error_details.
    """
    # The exception that the caller handles, if any, is not part of the parse error.
    caller_exception = sys.exception()
    details: str | None = None
    # Log and raise after the except block,
    # so that the mashumaro exception is not the context.
    try:
        return response_type.from_dict(data)
    except (LookupError, ValueError, TypeError, AttributeError) as err:
        if _LOGGER.isEnabledFor(logging.DEBUG):
            details = _safe_error_details(err, caller_exception)
    if details is not None:
        _LOGGER.debug("Invalid response for %s: %s", response_type.__name__, details)
    raise InvalidResponseError(f"Invalid response for {response_type.__name__}")


def _safe_error_details(
    err: BaseException,
    stop: BaseException | None = None,
) -> str:
    """Return the details of a parse error that are safe to log.

    Walk the exception chain from the outer model to the inner field.
    Use only the exception type, and for a mashumaro field error
    the model class and the field name. These come from the code.
    Never use the exception text: it can hold the invalid value.
    Stop at the stop exception, and add "..." when the chain is cut.
    """
    parts: list[str] = []
    current: BaseException | None = err
    while current is not None and current is not stop:
        if len(parts) == _MAX_CHAIN_LENGTH:
            parts.append("...")
            break
        part = type(current).__name__
        if isinstance(current, (MissingField, InvalidFieldValue)):
            # Use getattr, because an exception here would replace the
            # InvalidResponseError and chain the mashumaro exception.
            holder_name = getattr(current.holder_class, "__name__", "?")
            part = f"{part} {holder_name}.{current.field_name}"
        parts.append(part)
        # Also follow a suppressed context: only type names are logged.
        current = current.__cause__ or current.__context__
    return " > ".join(parts)
