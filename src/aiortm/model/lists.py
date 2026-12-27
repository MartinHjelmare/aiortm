"""Provide a model for lists."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from mashumaro import field_options
from mashumaro.mixins.json import DataClassJSONMixin

from ._api import ApiGroup
from ._normalize import flags_to_bool, normalize_list
from .response import BaseResponse, TransactionResponse


@dataclass
class ListResponse(DataClassJSONMixin):
    """Represent a response for a list."""

    id: int
    name: str
    deleted: bool
    locked: bool
    archived: bool
    position: int
    smart: bool
    list_filter: str | None = field(
        metadata=field_options(alias="filter"),
        default=None,
    )
    sort_order: int | None = field(
        default=None,
    )

    @classmethod
    def __pre_deserialize__(cls, d: dict[Any, Any]) -> dict[Any, Any]:
        """Convert RTM flag strings to booleans."""
        d = dict(d)
        flags_to_bool(d, ("deleted", "locked", "archived", "smart"))
        return d


@dataclass
class ListsResponse(BaseResponse):
    """Represent a response for a list of lists."""

    lists: list[ListResponse]

    @classmethod
    def __pre_deserialize__(cls, d: dict[Any, Any]) -> dict[Any, Any]:
        """Ensure that lists is a list of list items."""
        d = dict(d)
        normalize_list(d, "lists", "list")
        return d


@dataclass
class ListActionResponse(BaseResponse):
    """Represent a response for a list action."""

    transaction: TransactionResponse
    list: ListResponse


@dataclass
class Lists(ApiGroup):
    """Represent the lists model."""

    async def get_list(self) -> ListsResponse:
        """Get a list of lists."""
        return await self._call("rtm.lists.getList", ListsResponse)

    async def add(self, *, timeline: int, name: str) -> ListActionResponse:
        """Add a list."""
        return await self._call(
            "rtm.lists.add",
            ListActionResponse,
            timeline=timeline,
            name=name,
        )

    async def set_name(
        self,
        *,
        timeline: int,
        list_id: int,
        name: str,
    ) -> ListActionResponse:
        """Rename a list."""
        return await self._call(
            "rtm.lists.setName",
            ListActionResponse,
            timeline=timeline,
            list_id=list_id,
            name=name,
        )

    async def delete(self, *, timeline: int, list_id: int) -> ListActionResponse:
        """Delete a list."""
        return await self._call(
            "rtm.lists.delete",
            ListActionResponse,
            timeline=timeline,
            list_id=list_id,
        )
