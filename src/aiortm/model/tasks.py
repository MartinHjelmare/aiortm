"""Provide a model for tasks."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING, Any, Literal

from mashumaro import field_options
from mashumaro.mixins.json import DataClassJSONMixin

from ._normalize import (
    deleted_dict_list,
    deleted_required,
    empty_to_none,
    ensure_list,
    flags_to_bool,
    normalize_list,
    nullable_keys,
    unwrap_list,
)
from .response import BaseResponse, TransactionResponse, parse_response

if TYPE_CHECKING:
    from aiortm.client import Auth


@dataclass
class BaseModel(DataClassJSONMixin):
    """Represent a base model that turns an empty text to None.

    Only the fields that can be None get None for an empty text.
    A pre-deserialize hook changes only the fields of its own model
    and returns a copy: the data of the caller stays as it is.
    """

    @classmethod
    def __pre_deserialize__(cls, d: dict[Any, Any]) -> dict[Any, Any]:
        """Turn empty string to None for the fields that can be None."""
        d = dict(d)
        empty_to_none(d, nullable_keys(cls))
        return d


@dataclass
class NoteResponse(BaseModel):
    """Represent a response for a note."""

    id: int
    created: datetime = field(metadata={"deserialize": "ciso8601"})
    modified: datetime = field(metadata={"deserialize": "ciso8601"})
    title: str | None = None
    body: str | None = field(metadata=field_options(alias="$t"), default=None)


@dataclass
class TaskResponse(BaseModel):
    """Represent a response for a task."""

    id: int
    has_due_time: bool
    added: datetime = field(metadata={"deserialize": "ciso8601"})
    priority: Literal["N", "1", "2", "3"]
    postponed: int
    due: datetime | None = field(metadata={"deserialize": "ciso8601"}, default=None)
    completed: datetime | None = field(
        metadata={"deserialize": "ciso8601"},
        default=None,
    )
    deleted: datetime | None = field(
        metadata={"deserialize": "ciso8601"},
        default=None,
    )
    estimate: str | None = None

    @classmethod
    def __pre_deserialize__(cls, d: dict[Any, Any]) -> dict[Any, Any]:
        """Convert the RTM has_due_time flag string to a boolean."""
        d = super().__pre_deserialize__(d)
        flags_to_bool(d, ("has_due_time",))
        return d


@dataclass
class TaskSeriesResponse(BaseModel):
    """Represent a response for a task series."""

    id: int
    created: datetime = field(metadata={"deserialize": "ciso8601"})
    modified: datetime = field(metadata={"deserialize": "ciso8601"})
    name: str
    source: str
    tags: list[str]
    participants: list[str]
    notes: list[NoteResponse]
    task: list[TaskResponse]
    location_id: str | None = None
    url: str | None = None

    @classmethod
    def __pre_deserialize__(cls, d: dict[Any, Any]) -> dict[Any, Any]:
        """Normalise notes, tags, participants and task to lists."""
        d = super().__pre_deserialize__(d)
        normalize_list(d, "notes", "note")
        normalize_list(d, "tags", "tag")
        normalize_list(d, "task")
        if isinstance(participants := d.get("participants"), dict):
            d["participants"] = [
                contact.get("username", "")
                for contact in unwrap_list(participants, "contact")
            ]
        else:
            normalize_list(d, "participants")
        return d


@dataclass
class DeletedTaskResponse(BaseModel):
    """Represent a response for a deleted task."""

    id: int
    deleted: datetime = field(metadata={"deserialize": "ciso8601"})


@dataclass
class DeletedTaskSeriesResponse(BaseModel):
    """Represent a response for a task series with deleted tasks."""

    id: int
    task: list[DeletedTaskResponse]


@dataclass
class TaskListResponse(BaseModel):
    """Represent a response for a task list."""

    id: int
    taskseries: list[TaskSeriesResponse]
    current: datetime | None = field(
        metadata={"deserialize": "ciso8601"},
        default=None,
    )
    deleted: list[DeletedTaskSeriesResponse] = field(default_factory=list)

    @classmethod
    def __pre_deserialize__(cls, d: dict[Any, Any]) -> dict[Any, Any]:
        """Normalise taskseries and flatten the deleted element.

        A list without task series gets an empty list.
        RTM sends the tasks that were deleted since last_sync in a deleted
        element of the list: deleted > taskseries > task.
        An empty value gives an empty list. Another shape raises ValueError,
        thus get_list raises InvalidResponseError and no deletion is missed.
        """
        d = super().__pre_deserialize__(d)
        d["taskseries"] = ensure_list(d.get("taskseries"))
        if "deleted" not in d:
            return d
        deleted_series: list[dict[str, Any]] = []
        for deleted_item in deleted_dict_list(d["deleted"], "deleted"):
            for series in deleted_dict_list(
                deleted_required(deleted_item, "taskseries"),
                "taskseries",
            ):
                tasks = deleted_dict_list(deleted_required(series, "task"), "task")
                # A series without deleted tasks is not a deletion: skip it.
                if tasks:
                    deleted_series.append({**series, "task": tasks})
        d["deleted"] = deleted_series
        return d


@dataclass
class RootTaskResponse(BaseModel):
    """Represent a response for the root tasks object."""

    rev: str
    task_list: list[TaskListResponse] = field(
        metadata=field_options(alias="list"),
        default_factory=list,
    )

    @classmethod
    def __pre_deserialize__(cls, d: dict[Any, Any]) -> dict[Any, Any]:
        """Normalise list to a list of task lists.

        A last_sync response can have no list when nothing changed.
        """
        d = super().__pre_deserialize__(d)
        normalize_list(d, "list")
        return d


@dataclass
class NoteModifiedResponse(BaseResponse):
    """Represent a response for an added or edited note."""

    transaction: TransactionResponse
    note: NoteResponse


@dataclass
class NoteDeleteResponse(BaseResponse):
    """Represent a response for a deleted note."""

    transaction: TransactionResponse


@dataclass
class TaskModifiedResponse(BaseResponse):
    """Represent a response for a modified task."""

    transaction: TransactionResponse
    task_list: TaskListResponse = field(metadata=field_options(alias="list"))


@dataclass
class TasksResponse(BaseResponse):
    """Represent a response for a list of tasks."""

    tasks: RootTaskResponse


@dataclass
class Notes:
    """Represent the task notes model."""

    api: Auth

    async def add(
        self,
        *,
        timeline: int,
        list_id: int,
        taskseries_id: int,
        task_id: int,
        title: str,
        text: str,
    ) -> NoteModifiedResponse:
        """Add a note to a task."""
        result = await self.api.call_api_auth(
            "rtm.tasks.notes.add",
            timeline=timeline,
            list_id=list_id,
            taskseries_id=taskseries_id,
            task_id=task_id,
            note_title=title,
            note_text=text,
        )
        return parse_response(NoteModifiedResponse, result)

    async def edit(
        self,
        *,
        timeline: int,
        note_id: int,
        title: str,
        text: str,
    ) -> NoteModifiedResponse:
        """Edit a note."""
        result = await self.api.call_api_auth(
            "rtm.tasks.notes.edit",
            timeline=timeline,
            note_id=note_id,
            note_title=title,
            note_text=text,
        )
        return parse_response(NoteModifiedResponse, result)

    async def delete(
        self,
        *,
        timeline: int,
        note_id: int,
    ) -> NoteDeleteResponse:
        """Delete a note."""
        result = await self.api.call_api_auth(
            "rtm.tasks.notes.delete",
            timeline=timeline,
            note_id=note_id,
        )
        return parse_response(NoteDeleteResponse, result)


@dataclass
class Tasks:
    """Represent the tasks model."""

    api: Auth
    notes: Notes = field(init=False)

    def __post_init__(self) -> None:
        """Set up the instance."""
        self.notes = Notes(self.api)

    async def add(
        self,
        *,
        timeline: int,
        name: str,
        list_id: int | None = None,
        parse: bool | None = None,
    ) -> TaskModifiedResponse:
        """Add a task."""
        result = await self.api.call_api_auth(
            "rtm.tasks.add",
            timeline=timeline,
            name=name,
            list_id=list_id,
            parse="1" if parse else None,
        )
        return parse_response(TaskModifiedResponse, result)

    async def complete(
        self,
        *,
        timeline: int,
        list_id: int,
        taskseries_id: int,
        task_id: int,
    ) -> TaskModifiedResponse:
        """Complete a task."""
        result = await self.api.call_api_auth(
            "rtm.tasks.complete",
            timeline=timeline,
            list_id=list_id,
            taskseries_id=taskseries_id,
            task_id=task_id,
        )
        return parse_response(TaskModifiedResponse, result)

    async def uncomplete(
        self,
        *,
        timeline: int,
        list_id: int,
        taskseries_id: int,
        task_id: int,
    ) -> TaskModifiedResponse:
        """Uncomplete a task."""
        result = await self.api.call_api_auth(
            "rtm.tasks.uncomplete",
            timeline=timeline,
            list_id=list_id,
            taskseries_id=taskseries_id,
            task_id=task_id,
        )
        return parse_response(TaskModifiedResponse, result)

    async def delete(
        self,
        *,
        timeline: int,
        list_id: int,
        taskseries_id: int,
        task_id: int,
    ) -> TaskModifiedResponse:
        """Delete a task."""
        result = await self.api.call_api_auth(
            "rtm.tasks.delete",
            timeline=timeline,
            list_id=list_id,
            taskseries_id=taskseries_id,
            task_id=task_id,
        )
        return parse_response(TaskModifiedResponse, result)

    async def set_due_date(
        self,
        *,
        timeline: int,
        list_id: int,
        taskseries_id: int,
        task_id: int,
        due: datetime | str | None = None,
        has_due_time: bool | None = None,
        parse: bool | None = None,
    ) -> TaskModifiedResponse:
        """Set or clear the due date of a task.

        Pass a datetime or ISO-8601 string for *due* to set a due date.
        Omit *due* (leave as None) to clear it.
        Set *parse* to True to let RTM interpret a natural-language string.
        """
        due_string: str | None = None
        if isinstance(due, datetime):
            due_string = due.isoformat()
        elif isinstance(due, str):
            due_string = due
        result = await self.api.call_api_auth(
            "rtm.tasks.setDueDate",
            timeline=timeline,
            list_id=list_id,
            taskseries_id=taskseries_id,
            task_id=task_id,
            due=due_string,
            has_due_time="1" if has_due_time else None,
            parse="1" if parse else None,
        )
        return parse_response(TaskModifiedResponse, result)

    async def get_list(
        self,
        *,
        list_id: int | None = None,
        last_sync: datetime | None = None,
        task_filter: str | None = None,
    ) -> TasksResponse:
        """Get a list of tasks.

        Set *task_filter* to a string in the RTM search syntax to get only
        the tasks that match it, e.g. "status:incomplete".
        """
        last_sync_string: str | None = None
        if last_sync is not None:
            last_sync_string = last_sync.isoformat()

        result = await self.api.call_api_auth(
            "rtm.tasks.getList",
            list_id=list_id,
            filter=task_filter,
            last_sync=last_sync_string,
        )
        return parse_response(TasksResponse, result)

    async def set_name(
        self,
        *,
        timeline: int,
        list_id: int,
        taskseries_id: int,
        task_id: int,
        name: str,
    ) -> TaskModifiedResponse:
        """Rename a task."""
        result = await self.api.call_api_auth(
            "rtm.tasks.setName",
            timeline=timeline,
            list_id=list_id,
            taskseries_id=taskseries_id,
            task_id=task_id,
            name=name,
        )
        return parse_response(TaskModifiedResponse, result)
