"""Provide a base response model."""

from dataclasses import dataclass
from typing import Any, Generic, Literal, TypeVar

from mashumaro.mixins.json import DataClassJSONMixin

from aiortm.exceptions import InvalidResponseError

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
    """
    # Raise after the except block, so that the exception has no context.
    try:
        return response_type.from_dict(data)
    except (LookupError, ValueError, TypeError, AttributeError):
        pass
    raise InvalidResponseError(f"Invalid response for {response_type.__name__}")
