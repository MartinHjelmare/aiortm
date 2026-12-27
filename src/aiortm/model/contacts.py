"""Provide a model for contacts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from mashumaro.mixins.json import DataClassJSONMixin

from ._api import ApiGroup
from ._normalize import normalize_list
from .response import BaseResponse, TransactionResponse


@dataclass
class ContactResponse(DataClassJSONMixin):
    """Represent a response for a contact."""

    id: int
    fullname: str
    username: str


@dataclass
class ContactAddResponse(BaseResponse):
    """Represent a response for add contact."""

    transaction: TransactionResponse
    contact: ContactResponse


@dataclass
class ContactsResponse(BaseResponse):
    """Represent a response for a list of contacts."""

    # The API inconsistently returns an empty list when no contacts are present.
    contacts: list[ContactResponse]

    @classmethod
    def __pre_deserialize__(cls, d: dict[Any, Any]) -> dict[Any, Any]:
        """Ensure that contacts is a list of contacts."""
        d = dict(d)
        normalize_list(d, "contacts", "contact", strict=True)
        return d


@dataclass
class ContactDeleteResponse(BaseResponse):
    """Represent a response for delete contact."""

    transaction: TransactionResponse


@dataclass
class Contacts(ApiGroup):
    """Represent the contacts model."""

    async def add(self, *, timeline: int, contact: str) -> ContactAddResponse:
        """Add a contact."""
        return await self._call(
            "rtm.contacts.add",
            ContactAddResponse,
            timeline=timeline,
            contact=contact,
        )

    async def delete(self, *, timeline: int, contact_id: int) -> ContactDeleteResponse:
        """Delete a contact."""
        return await self._call(
            "rtm.contacts.delete",
            ContactDeleteResponse,
            timeline=timeline,
            contact_id=contact_id,
        )

    async def get_list(self) -> ContactsResponse:
        """Get a list of contacts."""
        return await self._call("rtm.contacts.getList", ContactsResponse)
