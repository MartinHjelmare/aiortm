"""Provide a model for timelines."""

from dataclasses import dataclass

from ._api import ApiGroup
from .response import BaseResponse


@dataclass
class TimelineResponse(BaseResponse):
    """Represent a response for a timeline."""

    timeline: int


@dataclass
class Timelines(ApiGroup):
    """Represent the timelines model."""

    async def create(self) -> TimelineResponse:
        """Create a timeline."""
        return await self._call("rtm.timelines.create", TimelineResponse)
