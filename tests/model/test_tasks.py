"""Test the tasks model."""

from __future__ import annotations

from collections.abc import Callable
import copy
from datetime import UTC, datetime
import json
import traceback
from typing import Any

from aiointercept import aiointercept
import ciso8601
from mashumaro.exceptions import MissingField
import pytest

from aiortm.client import AioRTMClient
from aiortm.exceptions import InvalidResponseError
from aiortm.model.response import parse_response
from aiortm.model.tasks import (
    DeletedTaskResponse,
    DeletedTaskSeriesResponse,
    RootTaskResponse,
    TaskListResponse,
    TaskModifiedResponse,
    TaskResponse,
    TaskSeriesResponse,
    TasksResponse,
)
from tests.util import load_fixture


@pytest.fixture(name="tasks_add", scope="module")
def tasks_add_fixture() -> str:
    """Return a response for rtm.tasks.add."""
    return load_fixture("tasks/add.json")


@pytest.fixture(name="tasks_set_name", scope="module")
def tasks_set_name_fixture() -> str:
    """Return a response for rtm.tasks.setName."""
    return load_fixture("tasks/set_name.json")


@pytest.fixture(name="response")
def response_fixture(request: pytest.FixtureRequest) -> str:
    """Return a response for the rtm api."""
    return load_fixture(request.param)


async def test_tasks_add(
    client: AioRTMClient,
    mock_response: aiointercept,
    tasks_add: str,
    timelines_create: str,
    generate_url: Callable[..., str],
) -> None:
    """Test tasks add."""
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            auth_token="test-token",
            method="rtm.timelines.create",
        ),
        body=timelines_create,
    )
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            auth_token="test-token",
            method="rtm.tasks.add",
            timeline=1234567890,
            name="Test task",
        ),
        body=tasks_add,
    )

    timeline_response = await client.rtm.timelines.create()
    timeline = timeline_response.timeline
    result = await client.rtm.tasks.add(timeline=timeline, name="Test task")

    assert result.stat == "ok"
    assert result.transaction.id == 12451745176
    assert result.transaction.undoable == 0
    assert result.task_list.id == 48730705
    assert result.task_list.taskseries[0].id == 493137362
    assert result.task_list.taskseries[0].created == datetime.fromisoformat(
        "2023-01-02T01:55:25+00:00",
    )
    assert result.task_list.taskseries[0].modified == datetime.fromisoformat(
        "2023-01-02T01:55:25+00:00",
    )
    assert result.task_list.taskseries[0].name == "Test task"
    assert result.task_list.taskseries[0].source == "api:test-api-key"
    assert result.task_list.taskseries[0].task[0].id == 924832826
    assert result.task_list.taskseries[0].task[0].added == datetime.fromisoformat(
        "2023-01-02T01:55:25+00:00",
    )


@pytest.mark.parametrize(
    ("method", "transaction", "modified", "completed", "deleted", "response"),
    [
        (
            "complete",
            12475899884,
            datetime.fromisoformat("2023-01-05T00:04:52+00:00"),
            datetime.fromisoformat("2023-01-05T00:04:52+00:00"),
            None,
            "tasks/complete.json",
        ),
        (
            "uncomplete",
            12475899885,
            datetime.fromisoformat("2023-01-05T01:00:00+00:00"),
            None,
            None,
            "tasks/uncomplete.json",
        ),
        (
            "delete",
            12476056249,
            datetime.fromisoformat("2023-01-05T00:34:45+00:00"),
            datetime.fromisoformat("2023-01-05T00:04:52+00:00"),
            datetime.fromisoformat("2023-01-05T00:34:45+00:00"),
            "tasks/delete.json",
        ),
    ],
    indirect=["response"],
)
async def test_tasks_complete_uncomplete_delete(
    client: AioRTMClient,
    mock_response: aiointercept,
    timelines_create: str,
    generate_url: Callable[..., str],
    method: str,
    transaction: int,
    modified: datetime,
    completed: datetime | None,
    deleted: datetime | None,
    response: str,
) -> None:
    """Test tasks complete, uncomplete and delete."""
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            auth_token="test-token",
            method="rtm.timelines.create",
        ),
        body=timelines_create,
    )
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            auth_token="test-token",
            method=f"rtm.tasks.{method}",
            timeline=1234567890,
            list_id=48730705,
            taskseries_id=493137362,
            task_id=924832826,
        ),
        body=response,
    )

    timeline_response = await client.rtm.timelines.create()
    timeline = timeline_response.timeline
    method_object = getattr(client.rtm.tasks, method)
    result = await method_object(
        timeline=timeline,
        list_id=48730705,
        taskseries_id=493137362,
        task_id=924832826,
    )

    assert result.stat == "ok"
    assert result.transaction.id == transaction
    assert result.transaction.undoable == 1
    assert result.task_list.id == 48730705
    assert result.task_list.taskseries[0].id == 493137362
    assert result.task_list.taskseries[0].created == datetime.fromisoformat(
        "2023-01-02T01:55:25+00:00",
    )
    assert result.task_list.taskseries[0].modified == modified
    assert result.task_list.taskseries[0].name == "Test task"
    assert result.task_list.taskseries[0].source == "api:test-api-key"
    assert result.task_list.taskseries[0].task[0].id == 924832826
    assert result.task_list.taskseries[0].task[0].completed == completed
    assert result.task_list.taskseries[0].task[0].deleted == deleted


@pytest.mark.parametrize(
    ("response", "response_params", "method_params", "current"),
    [
        (
            "tasks/get_list.json",
            {},
            {},
            None,
        ),
        (
            "tasks/get_list_last_sync.json",
            {"last_sync": "2022-05-18T14:27:08+00:00"},
            {"last_sync": datetime.fromisoformat("2022-05-18T14:27:08+00:00")},
            datetime.fromisoformat("2022-05-18T14:27:08+00:00"),
        ),
        (
            "tasks/get_list.json",
            {"filter": "status:incomplete"},
            {"task_filter": "status:incomplete"},
            None,
        ),
    ],
    indirect=["response"],
)
async def test_tasks_get_list(
    client: AioRTMClient,
    mock_response: aiointercept,
    generate_url: Callable[..., str],
    response: str,
    response_params: dict[str, Any],
    method_params: dict[str, Any],
    current: datetime | None,
) -> None:
    """Test tasks get list."""
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            auth_token="test-token",
            method="rtm.tasks.getList",
            **response_params,
        ),
        body=response,
    )

    result = await client.rtm.tasks.get_list(**method_params)

    assert result.stat == "ok"
    assert result.tasks.rev
    assert result.tasks.task_list[0].id == 48730705
    assert result.tasks.task_list[0].current == current
    assert result.tasks.task_list[0].taskseries[0].id == 493137362
    assert result.tasks.task_list[0].taskseries[0].created == datetime.fromisoformat(
        "2023-01-02T01:55:25+00:00",
    )
    assert result.tasks.task_list[0].taskseries[0].modified == datetime.fromisoformat(
        "2023-01-02T01:55:25+00:00",
    )
    assert result.tasks.task_list[0].taskseries[0].name == "Test task"
    assert result.tasks.task_list[0].taskseries[0].source == "api:test-api-key"
    assert result.tasks.task_list[0].taskseries[0].task[0].id == 924832826
    assert result.tasks.task_list[0].taskseries[0].task[
        0
    ].added == datetime.fromisoformat("2023-01-02T01:55:25+00:00")


@pytest.mark.parametrize(
    ("response", "deleted"),
    [
        (
            "tasks/get_list_last_sync.json",
            [[], [], [], []],
        ),
        (
            "tasks/get_list_last_sync_deleted.json",
            [
                [
                    DeletedTaskSeriesResponse(
                        id=475830808,
                        task=[
                            DeletedTaskResponse(
                                id=878061281,
                                deleted=datetime.fromisoformat(
                                    "2022-05-19T10:00:00+00:00",
                                ),
                            ),
                        ],
                    ),
                ],
                [
                    DeletedTaskSeriesResponse(
                        id=650390,
                        task=[
                            DeletedTaskResponse(
                                id=815255,
                                deleted=datetime.fromisoformat(
                                    "2022-05-20T11:30:00+00:00",
                                ),
                            ),
                        ],
                    ),
                ],
            ],
        ),
    ],
    indirect=["response"],
    ids=["no_deleted", "deleted"],
)
async def test_tasks_get_list_last_sync_deleted(
    client: AioRTMClient,
    mock_response: aiointercept,
    generate_url: Callable[..., str],
    response: str,
    deleted: list[list[DeletedTaskSeriesResponse]],
) -> None:
    """Test tasks get list with last_sync reports deleted tasks."""
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            auth_token="test-token",
            method="rtm.tasks.getList",
            last_sync="2022-05-18T14:27:08+00:00",
        ),
        body=response,
    )

    result = await client.rtm.tasks.get_list(
        last_sync=datetime.fromisoformat("2022-05-18T14:27:08+00:00"),
    )

    assert [task_list.deleted for task_list in result.tasks.task_list] == deleted
    # The changed task series and the deleted attribute of a task are kept.
    first_list = result.tasks.task_list[0]
    assert first_list.taskseries[0].id == 493137362
    assert first_list.taskseries[0].task[0].deleted is None


async def test_tasks_get_list_last_sync_no_list(
    client: AioRTMClient,
    mock_response: aiointercept,
    generate_url: Callable[..., str],
) -> None:
    """Test tasks get list with last_sync and a response without a list."""
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            auth_token="test-token",
            method="rtm.tasks.getList",
            last_sync="2022-05-18T14:27:08+00:00",
        ),
        body=load_fixture("tasks/get_list_last_sync_no_list.json"),
    )

    result = await client.rtm.tasks.get_list(
        last_sync=datetime.fromisoformat("2022-05-18T14:27:08+00:00"),
    )

    assert result.stat == "ok"
    assert result.tasks.rev == "828de7te6o7skrgkhnd0jxkwi9e8orv"
    assert result.tasks.task_list == []


_DELETED_TASK = {"id": "815255", "deleted": "2015-05-08T14:26:47Z"}
_DELETED_TASK_2 = {"id": "815256", "deleted": "2015-05-08T14:26:48Z"}
_EXPECTED_DELETED_TASK = DeletedTaskResponse(
    id=815255,
    deleted=datetime.fromisoformat("2015-05-08T14:26:47+00:00"),
)
_EXPECTED_DELETED_TASK_2 = DeletedTaskResponse(
    id=815256,
    deleted=datetime.fromisoformat("2015-05-08T14:26:48+00:00"),
)


@pytest.mark.parametrize(
    ("deleted", "expected"),
    [
        (
            {"taskseries": {"id": "650390", "task": _DELETED_TASK}},
            [DeletedTaskSeriesResponse(id=650390, task=[_EXPECTED_DELETED_TASK])],
        ),
        (
            [{"taskseries": [{"id": "650390", "task": [_DELETED_TASK]}]}],
            [DeletedTaskSeriesResponse(id=650390, task=[_EXPECTED_DELETED_TASK])],
        ),
        (
            [
                {"taskseries": [{"id": "650390", "task": [_DELETED_TASK]}]},
                {"taskseries": {"id": "650391", "task": _DELETED_TASK_2}},
            ],
            [
                DeletedTaskSeriesResponse(id=650390, task=[_EXPECTED_DELETED_TASK]),
                DeletedTaskSeriesResponse(id=650391, task=[_EXPECTED_DELETED_TASK_2]),
            ],
        ),
        (
            {
                "taskseries": [
                    {"id": "650390", "task": [_DELETED_TASK, _DELETED_TASK_2]},
                ],
            },
            [
                DeletedTaskSeriesResponse(
                    id=650390,
                    task=[_EXPECTED_DELETED_TASK, _EXPECTED_DELETED_TASK_2],
                ),
            ],
        ),
        ({}, []),
        ([], []),
        ("", []),
        (None, []),
        ({"taskseries": ""}, []),
        ({"taskseries": {"id": "650390", "task": ""}}, []),
    ],
)
def test_task_list_response_deleted(
    deleted: object,
    expected: list[DeletedTaskSeriesResponse],
) -> None:
    """Test the forms of the deleted element of a task list."""
    data = {"id": "48730705", "taskseries": [], "deleted": deleted}
    task_list = TaskListResponse.from_dict(data)

    assert task_list.deleted == expected
    # A second parse of the same dict gives the same result.
    assert TaskListResponse.from_dict(data).deleted == expected


@pytest.mark.parametrize(
    "deleted",
    [
        "0",
        [""],
        [{}],
        [_DELETED_TASK],
        {"id": "650390", "task": _DELETED_TASK},
        {"taskseries": "650390"},
        {"taskseries": {"id": "650390"}},
        {"taskseries": [{"id": "650390", "task": [_DELETED_TASK, ""]}]},
    ],
)
def test_task_list_response_deleted_unknown_shape(deleted: object) -> None:
    """Test that a deleted element with an unknown shape raises an error."""
    with pytest.raises(ValueError, match="the deleted element"):
        TaskListResponse.from_dict(
            {"id": "48730705", "taskseries": [], "deleted": deleted},
        )


async def test_tasks_get_list_last_sync_deleted_unknown_shape(
    client: AioRTMClient,
    mock_response: aiointercept,
    generate_url: Callable[..., str],
) -> None:
    """Test that get_list raises InvalidResponseError for an unknown shape."""
    data = json.loads(load_fixture("tasks/get_list_last_sync_deleted.json"))
    data["rsp"]["tasks"]["list"][1]["deleted"] = [{"id": "650390"}]
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            auth_token="test-token",
            method="rtm.tasks.getList",
            last_sync="2022-05-18T14:27:08+00:00",
        ),
        body=json.dumps(data),
    )

    with pytest.raises(InvalidResponseError):
        await client.rtm.tasks.get_list(
            last_sync=datetime.fromisoformat("2022-05-18T14:27:08+00:00"),
        )


def test_task_list_response_no_deleted() -> None:
    """Test a task list without a deleted element."""
    task_list = TaskListResponse.from_dict({"id": "48730705", "taskseries": []})

    assert task_list.deleted == []


def test_task_response_datetime_parser(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that the datetime fields are parsed with ciso8601."""
    parsed: list[str] = []
    parse_datetime = ciso8601.parse_datetime

    def spy_parse_datetime(value: str) -> datetime:
        parsed.append(value)
        return parse_datetime(value)

    monkeypatch.setattr(ciso8601, "parse_datetime", spy_parse_datetime)

    task = TaskResponse.from_dict(
        {
            "id": "924832826",
            "due": "2023-01-03T00:00:00Z",
            "has_due_time": "0",
            "added": "2023-01-02T01:55:25Z",
            "completed": "",
            "deleted": "",
            "priority": "N",
            "postponed": "0",
            "estimate": "",
        },
    )

    assert parsed == ["2023-01-02T01:55:25Z", "2023-01-03T00:00:00Z"]
    assert task.added == datetime(2023, 1, 2, 1, 55, 25, tzinfo=UTC)
    assert task.due == datetime(2023, 1, 3, tzinfo=UTC)
    assert task.completed is None


@pytest.mark.parametrize(
    ("postponed_value", "postponed"),
    [
        ("0", 0),
        ("1", 1),
        ("2", 2),
    ],
)
def test_task_response_postponed(postponed_value: str, postponed: int) -> None:
    """Test that postponed is parsed as the number of times a task was postponed."""
    task = TaskResponse.from_dict(
        {
            "id": "924832826",
            "due": "",
            "has_due_time": "0",
            "added": "2023-01-02T01:55:25Z",
            "completed": "",
            "deleted": "",
            "priority": "N",
            "postponed": postponed_value,
            "estimate": "",
        },
    )

    assert task.postponed == postponed
    assert type(task.postponed) is int


async def test_tasks_set_name(
    client: AioRTMClient,
    mock_response: aiointercept,
    timelines_create: str,
    generate_url: Callable[..., str],
    tasks_set_name: str,
) -> None:
    """Test tasks set name."""
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            auth_token="test-token",
            method="rtm.timelines.create",
        ),
        body=timelines_create,
    )
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            auth_token="test-token",
            method="rtm.tasks.setName",
            timeline=1234567890,
            list_id=48730705,
            taskseries_id=493427774,
            task_id=925539907,
            name="Renamed task",
        ),
        body=tasks_set_name,
    )

    timeline_response = await client.rtm.timelines.create()
    timeline = timeline_response.timeline
    result = await client.rtm.tasks.set_name(
        timeline=timeline,
        list_id=48730705,
        taskseries_id=493427774,
        task_id=925539907,
        name="Renamed task",
    )

    assert result.stat == "ok"
    assert result.transaction.id == 12476388930
    assert result.transaction.undoable == 1
    assert result.task_list.id == 48730705
    assert result.task_list.taskseries[0].id == 493427774
    assert result.task_list.taskseries[0].created == datetime.fromisoformat(
        "2023-01-05T01:39:14+00:00",
    )
    assert result.task_list.taskseries[0].modified == datetime.fromisoformat(
        "2023-01-05T01:42:01+00:00",
    )
    assert result.task_list.taskseries[0].name == "Renamed task"
    assert result.task_list.taskseries[0].source == "api:test-api-key"
    assert result.task_list.taskseries[0].task[0].id == 925539907
    assert result.task_list.taskseries[0].task[0].added == datetime.fromisoformat(
        "2023-01-05T01:39:14+00:00",
    )


@pytest.mark.parametrize(
    (
        "response",
        "response_params",
        "method_params",
        "due",
        "has_due_time",
        "transaction",
    ),
    [
        (
            "tasks/set_due_date.json",
            {
                "due": "2023-01-10T14:00:00+00:00",
                "has_due_time": "1",
            },
            {
                "due": datetime.fromisoformat("2023-01-10T14:00:00+00:00"),
                "has_due_time": True,
            },
            datetime.fromisoformat("2023-01-10T14:00:00+00:00"),
            True,
            12500000001,
        ),
        (
            "tasks/set_due_date.json",
            {
                "due": "2023-01-10T14:00:00+00:00",
                "has_due_time": "1",
            },
            {
                "due": "2023-01-10T14:00:00+00:00",
                "has_due_time": True,
            },
            datetime.fromisoformat("2023-01-10T14:00:00+00:00"),
            True,
            12500000001,
        ),
        (
            "tasks/set_due_date_clear.json",
            {},
            {},
            None,
            False,
            12500000002,
        ),
    ],
    indirect=["response"],
)
async def test_tasks_set_due_date(
    client: AioRTMClient,
    mock_response: aiointercept,
    timelines_create: str,
    generate_url: Callable[..., str],
    response: str,
    response_params: dict[str, Any],
    method_params: dict[str, Any],
    due: datetime | None,
    transaction: int,
    *,
    has_due_time: bool,
) -> None:
    """Test tasks set due date."""
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            auth_token="test-token",
            method="rtm.timelines.create",
        ),
        body=timelines_create,
    )
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            auth_token="test-token",
            method="rtm.tasks.setDueDate",
            timeline=1234567890,
            list_id=48730705,
            taskseries_id=493137362,
            task_id=924832826,
            **response_params,
        ),
        body=response,
    )

    timeline_response = await client.rtm.timelines.create()
    timeline = timeline_response.timeline
    result = await client.rtm.tasks.set_due_date(
        timeline=timeline,
        list_id=48730705,
        taskseries_id=493137362,
        task_id=924832826,
        **method_params,
    )

    assert result.stat == "ok"
    assert result.transaction.id == transaction
    assert result.transaction.undoable == 1
    assert result.task_list.id == 48730705
    assert result.task_list.taskseries[0].id == 493137362
    assert result.task_list.taskseries[0].task[0].id == 924832826
    assert result.task_list.taskseries[0].task[0].due == due
    assert result.task_list.taskseries[0].task[0].has_due_time is has_due_time


async def test_tasks_get_list_with_notes(
    client: AioRTMClient,
    mock_response: aiointercept,
    generate_url: Callable[..., str],
) -> None:
    """Test tasks get list returns parsed notes."""
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            auth_token="test-token",
            method="rtm.tasks.getList",
        ),
        body=load_fixture("tasks/get_list_with_notes.json"),
    )

    result = await client.rtm.tasks.get_list()

    assert result.stat == "ok"
    taskseries = result.tasks.task_list[0].taskseries[0]
    assert len(taskseries.notes) == 2
    assert taskseries.notes[0].id == 118703500
    assert taskseries.notes[0].body == "Note 2."
    assert taskseries.notes[0].title is None
    assert taskseries.notes[1].id == 118701722
    assert taskseries.notes[1].body == "Note 1."


async def test_tasks_get_list_with_tags_and_participants(
    client: AioRTMClient,
    mock_response: aiointercept,
    generate_url: Callable[..., str],
) -> None:
    """Test tasks get list returns parsed tags and participants."""
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            auth_token="test-token",
            method="rtm.tasks.getList",
        ),
        body=load_fixture("tasks/get_list_with_tags_and_participants.json"),
    )

    result = await client.rtm.tasks.get_list()

    assert result.stat == "ok"
    taskseries = result.tasks.task_list[0].taskseries[0]
    assert taskseries.tags == ["shopping", "urgent"]
    assert taskseries.participants == ["testuser"]


async def test_tasks_notes_add(
    client: AioRTMClient,
    mock_response: aiointercept,
    timelines_create: str,
    generate_url: Callable[..., str],
) -> None:
    """Test tasks notes add."""
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            auth_token="test-token",
            method="rtm.timelines.create",
        ),
        body=timelines_create,
    )
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            auth_token="test-token",
            method="rtm.tasks.notes.add",
            timeline=1234567890,
            list_id=48730705,
            taskseries_id=493137362,
            task_id=924832826,
            note_title="My Note",
            note_text="Note body text.",
        ),
        body=load_fixture("tasks/notes/add.json"),
    )

    timeline_response = await client.rtm.timelines.create()
    timeline = timeline_response.timeline
    result = await client.rtm.tasks.notes.add(
        timeline=timeline,
        list_id=48730705,
        taskseries_id=493137362,
        task_id=924832826,
        title="My Note",
        text="Note body text.",
    )

    assert result.stat == "ok"
    assert result.transaction.id == 12600000001
    assert result.transaction.undoable == 1
    assert result.note.id == 118703500
    assert result.note.title == "My Note"
    assert result.note.body == "Note body text."
    assert result.note.created == datetime.fromisoformat("2026-08-06T19:18:14+00:00")
    assert result.note.modified == datetime.fromisoformat("2026-08-06T19:18:14+00:00")


async def test_tasks_notes_edit(
    client: AioRTMClient,
    mock_response: aiointercept,
    timelines_create: str,
    generate_url: Callable[..., str],
) -> None:
    """Test tasks notes edit."""
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            auth_token="test-token",
            method="rtm.timelines.create",
        ),
        body=timelines_create,
    )
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            auth_token="test-token",
            method="rtm.tasks.notes.edit",
            timeline=1234567890,
            note_id=118703500,
            note_title="Updated Note",
            note_text="Updated note body.",
        ),
        body=load_fixture("tasks/notes/edit.json"),
    )

    timeline_response = await client.rtm.timelines.create()
    timeline = timeline_response.timeline
    result = await client.rtm.tasks.notes.edit(
        timeline=timeline,
        note_id=118703500,
        title="Updated Note",
        text="Updated note body.",
    )

    assert result.stat == "ok"
    assert result.transaction.id == 12600000002
    assert result.transaction.undoable == 1
    assert result.note.id == 118703500
    assert result.note.title == "Updated Note"
    assert result.note.body == "Updated note body."
    assert result.note.modified == datetime.fromisoformat("2026-08-06T20:00:00+00:00")


async def test_tasks_notes_delete(
    client: AioRTMClient,
    mock_response: aiointercept,
    timelines_create: str,
    generate_url: Callable[..., str],
) -> None:
    """Test tasks notes delete."""
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            auth_token="test-token",
            method="rtm.timelines.create",
        ),
        body=timelines_create,
    )
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            auth_token="test-token",
            method="rtm.tasks.notes.delete",
            timeline=1234567890,
            note_id=118703500,
        ),
        body=load_fixture("tasks/notes/delete.json"),
    )

    timeline_response = await client.rtm.timelines.create()
    timeline = timeline_response.timeline
    result = await client.rtm.tasks.notes.delete(
        timeline=timeline,
        note_id=118703500,
    )

    assert result.stat == "ok"
    assert result.transaction.id == 12600000003
    assert result.transaction.undoable == 1


@pytest.mark.parametrize(
    ("has_due_time_value", "has_due_time"),
    [
        ("0", False),
        ("1", True),
        (True, True),
    ],
)
def test_task_response_has_due_time(
    *,
    has_due_time_value: str | bool,
    has_due_time: bool,
) -> None:
    """Test that has_due_time is parsed from the RTM flag string."""
    task = TaskResponse.from_dict(
        {
            "id": "924832826",
            "due": "",
            "has_due_time": has_due_time_value,
            "added": "2023-01-02T01:55:25Z",
            "completed": "",
            "deleted": "",
            "priority": "N",
            "postponed": "0",
            "estimate": "",
        },
    )

    assert task.has_due_time is has_due_time


async def test_tasks_set_name_invalid_response_has_no_api_key(
    client: AioRTMClient,
    mock_response: aiointercept,
    tasks_set_name: str,
    generate_url: Callable[..., str],
) -> None:
    """Test that a model error does not put the API key in the traceback."""
    data = json.loads(tasks_set_name)
    data["rsp"]["list"]["taskseries"][0]["task"][0]["priority"] = "X"
    mock_response.get(
        generate_url(
            api_key="test-api-key",
            auth_token="test-token",
            method="rtm.tasks.setName",
            timeline=1234567890,
            list_id=48730705,
            taskseries_id=493427774,
            task_id=925539907,
            name="Renamed task",
        ),
        body=json.dumps(data),
    )

    with pytest.raises(InvalidResponseError) as err:
        await client.rtm.tasks.set_name(
            timeline=1234567890,
            list_id=48730705,
            taskseries_id=493427774,
            task_id=925539907,
            name="Renamed task",
        )

    assert str(err.value) == "Invalid response for TaskModifiedResponse"
    traceback_text = "".join(traceback.format_exception(err.value))
    assert "test-api-key" not in traceback_text


_TASK = {
    "id": "924832826",
    "due": "",
    "has_due_time": "0",
    "added": "2023-01-02T01:55:25Z",
    "completed": "",
    "deleted": "",
    "priority": "N",
    "postponed": "0",
    "estimate": "",
}
_NOTE = {
    "id": "169624999",
    "created": "2015-05-07T10:19:54Z",
    "modified": "2015-05-07T10:19:54Z",
    "title": "",
    "$t": "",
}
_TASK_SERIES = {
    "id": "493137362",
    "created": "2023-01-02T01:55:25Z",
    "modified": "2023-01-02T01:55:25Z",
    "name": "Test task",
    "source": "js",
    "url": "",
    "location_id": "",
    "tags": [],
    "participants": [],
    "notes": [],
    "task": [_TASK],
}


@pytest.mark.parametrize(
    ("changes", "attribute", "expected"),
    [
        ({"tags": {"tag": "home"}}, "tags", ["home"]),
        ({"tags": {"tag": ["home", "work"]}}, "tags", ["home", "work"]),
        ({"tags": ""}, "tags", []),
        (
            {"participants": {"contact": {"id": "1", "username": "john"}}},
            "participants",
            ["john"],
        ),
        ({"participants": ""}, "participants", []),
        ({"participants": ["john"]}, "participants", ["john"]),
        ({"notes": {"note": _NOTE}}, "notes", 1),
        ({"notes": ""}, "notes", []),
        ({"task": _TASK}, "task", 1),
        ({"name": ""}, "name", ""),
        ({"source": ""}, "source", ""),
    ],
)
def test_task_series_response_shapes(
    changes: dict[str, Any],
    attribute: str,
    expected: object,
) -> None:
    """Test the forms of the fields of a task series."""
    task_series = TaskSeriesResponse.from_dict(_TASK_SERIES | changes)

    value = getattr(task_series, attribute)
    if isinstance(expected, int):
        assert len(value) == expected
    else:
        assert value == expected


def test_note_response_empty_text() -> None:
    """Test that an empty title and body of a note become None."""
    note = TaskSeriesResponse.from_dict(_TASK_SERIES | {"notes": [_NOTE]}).notes[0]

    assert note.title is None
    assert note.body is None


@pytest.mark.parametrize(
    "tasks",
    [
        {"rev": "abc", "list": {"id": "1", "taskseries": _TASK_SERIES}},
        {"rev": "abc", "list": [{"id": "1", "taskseries": [_TASK_SERIES]}]},
    ],
)
def test_root_task_response_one_item_as_dict(tasks: dict[str, Any]) -> None:
    """Test that one task list and one task series can be a dict."""
    root = RootTaskResponse.from_dict(tasks)

    assert len(root.task_list) == 1
    assert root.task_list[0].taskseries[0].id == 493137362
    assert root.task_list[0].taskseries[0].task[0].id == 924832826


def test_task_list_response_no_taskseries() -> None:
    """Test that a task list without task series gets an empty list."""
    assert TaskListResponse.from_dict({"id": "1"}).taskseries == []


@pytest.mark.parametrize(
    "fixture",
    [
        "tasks/get_list.json",
        "tasks/get_list_with_notes.json",
        "tasks/get_list_with_tags_and_participants.json",
        "tasks/get_list_last_sync_deleted.json",
        "tasks/add.json",
    ],
)
def test_parse_keeps_data_of_caller(fixture: str) -> None:
    """Test that a parse does not change the data and a second parse is equal."""
    data = json.loads(load_fixture(fixture))["rsp"]
    expected_data = copy.deepcopy(data)
    response_type = TasksResponse if "tasks" in data else TaskModifiedResponse

    first = response_type.from_dict(data)

    assert data == expected_data
    assert response_type.from_dict(data) == first


@pytest.mark.parametrize("key", ["tags", "participants", "notes", "task"])
def test_task_series_response_missing_list(key: str) -> None:
    """Test that a missing list of a task series stays an error."""
    data = {k: v for k, v in _TASK_SERIES.items() if k != key}

    with pytest.raises(MissingField):
        TaskSeriesResponse.from_dict(data)


def test_task_series_response_participant_not_dict() -> None:
    """Test that a participant in the contact form that is not a dict is an error."""
    with pytest.raises(InvalidResponseError):
        parse_response(
            TaskSeriesResponse,
            _TASK_SERIES | {"participants": {"contact": [5]}},
        )
