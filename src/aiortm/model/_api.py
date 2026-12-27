"""Provide a base class for the groups of API methods."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from mashumaro.mixins.json import DataClassJSONMixin

from .response import parse_response

if TYPE_CHECKING:
    from aiortm.client import Auth


@dataclass
class ApiGroup:
    """Represent a group of API methods that require authentication."""

    api: Auth

    async def _call[ResponseT: DataClassJSONMixin](
        self,
        api_method: str,
        response_type: type[ResponseT],
        /,
        **params: Any,  # noqa: ANN401
    ) -> ResponseT:
        """Call the API method and parse the result into the response type."""
        result = await self.api.call_api_auth(api_method, **params)
        return parse_response(response_type, result)
