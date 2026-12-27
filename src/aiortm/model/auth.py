"""Provide a model for authentication."""

from dataclasses import dataclass, field

from mashumaro.helper import pass_through
from mashumaro.mixins.json import DataClassJSONMixin

from .response import BaseResponse


@dataclass
class AuthUserResponse(DataClassJSONMixin):
    """Represent the user of an auth response."""

    id: str
    username: str
    fullname: str


@dataclass
class AuthResponse(DataClassJSONMixin):
    """Represent an auth response.

    The token is not in the repr, so that a log or a print does not show it.
    """

    token: str = field(
        repr=False,
        metadata={"serialization_strategy": pass_through},
    )
    perms: str
    user: AuthUserResponse

    def __post_init__(self) -> None:
        """Check the token.

        The token is passed through without conversion.
        mashumaro would convert it with str(),
        thus a missing token (null) would become the text "None".
        """
        if not isinstance(self.token, str) or not self.token:
            raise TypeError("The token is not valid")


@dataclass
class AuthRootResponse(BaseResponse):
    """Represent the root of an auth response."""

    auth: AuthResponse
