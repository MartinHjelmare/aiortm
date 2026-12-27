"""Test the response model."""

from __future__ import annotations

import json
import logging
from typing import Any

from mashumaro.exceptions import InvalidFieldValue, MissingField
import pytest

from aiortm.exceptions import InvalidResponseError
from aiortm.model.auth import AuthRootResponse
from aiortm.model.lists import ListsResponse
from aiortm.model.response import _safe_error_details, parse_response
from aiortm.model.tasks import TasksResponse
from tests.util import load_fixture

SECRET = "secret-api-key"


def _tasks_data() -> dict[str, Any]:
    """Return the data of a tasks get list response."""
    data: dict[str, Any] = json.loads(load_fixture("tasks/get_list.json"))["rsp"]
    return data


def _parse_error_records(
    caplog: pytest.LogCaptureFixture,
) -> list[logging.LogRecord]:
    """Return the log records of the parse error log."""
    return [
        record
        for record in caplog.records
        if record.name == "aiortm.model" and record.msg == "Invalid response for %s: %s"
    ]


def test_parse_response_invalid_value_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test that a nested invalid value logs the field path, not the value."""
    data = _tasks_data()
    data["tasks"]["list"][0]["taskseries"][0]["created"] = SECRET

    with pytest.raises(InvalidResponseError) as err:
        parse_response(TasksResponse, data)

    assert str(err.value) == "Invalid response for TasksResponse"
    assert err.value.__context__ is None
    assert err.value.__cause__ is None
    records = _parse_error_records(caplog)
    assert len(records) == 1
    record = records[0]
    assert record.levelno == logging.DEBUG
    assert record.exc_info is None
    assert record.getMessage() == (
        "Invalid response for TasksResponse: "
        "InvalidFieldValue TasksResponse.tasks > "
        "InvalidFieldValue RootTaskResponse.task_list > "
        "InvalidFieldValue TaskListResponse.taskseries > "
        "InvalidFieldValue TaskSeriesResponse.created > "
        "ValueError"
    )
    assert SECRET not in caplog.text


def test_parse_response_missing_field_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test that a nested missing field logs the field path."""
    data = _tasks_data()
    del data["tasks"]["list"][0]["taskseries"][0]["task"][0]["added"]
    data["tasks"]["list"][0]["taskseries"][0]["name"] = SECRET

    with pytest.raises(InvalidResponseError) as err:
        parse_response(TasksResponse, data)

    assert str(err.value) == "Invalid response for TasksResponse"
    records = _parse_error_records(caplog)
    assert len(records) == 1
    assert records[0].getMessage() == (
        "Invalid response for TasksResponse: "
        "InvalidFieldValue TasksResponse.tasks > "
        "InvalidFieldValue RootTaskResponse.task_list > "
        "InvalidFieldValue TaskListResponse.taskseries > "
        "InvalidFieldValue TaskSeriesResponse.task > "
        "MissingField TaskResponse.added"
    )
    assert SECRET not in caplog.text


@pytest.mark.parametrize(
    ("data", "expected_details"),
    [
        ({"stat": "ok"}, "MissingField ListsResponse.lists"),
        (
            {"stat": "ok", "lists": SECRET},
            "InvalidFieldValue ListsResponse.lists > ValueError",
        ),
        (
            {"stat": "ok", "lists": {"list": [{"id": SECRET}]}},
            (
                "InvalidFieldValue ListsResponse.lists > "
                "InvalidFieldValue ListResponse.id > ValueError"
            ),
        ),
    ],
)
def test_parse_response_error_type_only_logged(
    caplog: pytest.LogCaptureFixture,
    data: dict[str, Any],
    expected_details: str,
) -> None:
    """Test that the chain logs only the types and the field paths."""
    with pytest.raises(InvalidResponseError) as err:
        parse_response(ListsResponse, data)

    assert str(err.value) == "Invalid response for ListsResponse"
    records = _parse_error_records(caplog)
    assert len(records) == 1
    assert records[0].getMessage() == (
        f"Invalid response for ListsResponse: {expected_details}"
    )
    assert SECRET not in caplog.text


def test_parse_response_not_logged_above_debug(
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that no details are made when the debug level is off."""
    caplog.set_level(logging.INFO)

    def fail(*_args: BaseException | None) -> str:
        raise AssertionError

    monkeypatch.setattr("aiortm.model.response._safe_error_details", fail)

    with pytest.raises(InvalidResponseError) as err:
        parse_response(ListsResponse, {"stat": "ok"})

    assert str(err.value) == "Invalid response for ListsResponse"
    assert not _parse_error_records(caplog)


@pytest.mark.parametrize(
    ("chain_length", "expected_details"),
    [
        (10, " > ".join(["MissingField ListsResponse.name"] * 10)),
        (11, " > ".join([*["MissingField ListsResponse.name"] * 10, "..."])),
    ],
)
def test_safe_error_details_chain_limit(
    chain_length: int,
    expected_details: str,
) -> None:
    """Test that the walk of the exception chain stops after 10 links."""
    err: BaseException | None = None
    for _ in range(chain_length):
        outer = MissingField("name", str, ListsResponse)
        outer.__context__ = err
        err = outer
    assert err is not None

    assert _safe_error_details(err) == expected_details


def test_safe_error_details_chain_cycle() -> None:
    """Test that the walk of an exception chain with a cycle stops."""
    first = MissingField("name", str, ListsResponse)
    second = KeyError(SECRET)
    first.__context__ = second
    second.__context__ = first

    details = _safe_error_details(first)

    assert details == " > ".join(
        [*["MissingField ListsResponse.name", "KeyError"] * 5, "..."],
    )
    assert SECRET not in details


def test_safe_error_details_cause() -> None:
    """Test that the cause is used before the context."""
    err = InvalidFieldValue("lists", list, SECRET, ListsResponse, msg=SECRET)
    err.__cause__ = TypeError(SECRET)
    err.__context__ = KeyError(SECRET)

    details = _safe_error_details(err)

    assert details == "InvalidFieldValue ListsResponse.lists > TypeError"
    assert SECRET not in details


def test_safe_error_details_holder_class_without_name() -> None:
    """Test that a holder class without a name does not raise."""
    err = MissingField("name", str, None)  # ty: ignore[invalid-argument-type]

    assert _safe_error_details(err) == "MissingField ?.name"


def test_parse_response_caller_exception_not_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test that the exception that the caller handles is not in the details."""
    caller_err = RuntimeError(SECRET)
    try:
        raise caller_err
    except RuntimeError:
        with pytest.raises(InvalidResponseError) as err:
            parse_response(ListsResponse, {"stat": "ok"})

    assert err.value.__context__ is caller_err
    assert err.value.__cause__ is None

    records = _parse_error_records(caplog)
    assert len(records) == 1
    assert records[0].getMessage() == (
        "Invalid response for ListsResponse: MissingField ListsResponse.lists"
    )


def test_parse_response_log_handler_error_no_value(
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Test that an error in a log handler does not print the invalid value."""

    class FailingHandler(logging.Handler):
        """Represent a log handler that fails."""

        def emit(self, record: logging.LogRecord) -> None:
            """Fail to emit the record, as a stream handler does."""
            try:
                raise OSError  # noqa: TRY301
            except OSError:
                self.handleError(record)

    handler = FailingHandler()
    logger = logging.getLogger("aiortm.model")
    logger.addHandler(handler)
    try:
        with pytest.raises(InvalidResponseError) as err:
            parse_response(ListsResponse, {"stat": "ok", "lists": SECRET})
    finally:
        logger.removeHandler(handler)

    assert err.value.__context__ is None
    assert err.value.__cause__ is None
    assert len(_parse_error_records(caplog)) == 1
    captured = capsys.readouterr()
    assert "OSError" in captured.err
    assert SECRET not in captured.err


@pytest.mark.parametrize(
    ("auth", "expected_details"),
    [
        (
            {"token": SECRET, "perms": "delete"},
            "InvalidFieldValue AuthRootResponse.auth > MissingField AuthResponse.user",
        ),
        (
            {
                "token": SECRET,
                "perms": "delete",
                "user": {"id": "1", "username": SECRET},
            },
            (
                "InvalidFieldValue AuthRootResponse.auth > "
                "InvalidFieldValue AuthResponse.user > "
                "MissingField AuthUserResponse.fullname"
            ),
        ),
        (
            {
                "token": [SECRET],
                "perms": "delete",
                "user": {"id": "1", "username": "u", "fullname": "f"},
            },
            "InvalidFieldValue AuthRootResponse.auth > TypeError",
        ),
    ],
)
def test_parse_response_auth_token_not_logged(
    caplog: pytest.LogCaptureFixture,
    auth: dict[str, Any],
    expected_details: str,
) -> None:
    """Test that the token of an invalid auth response is not logged."""
    with pytest.raises(InvalidResponseError) as err:
        parse_response(AuthRootResponse, {"stat": "ok", "auth": auth})

    assert str(err.value) == "Invalid response for AuthRootResponse"
    assert err.value.__context__ is None
    records = _parse_error_records(caplog)
    assert len(records) == 1
    assert records[0].getMessage() == (
        f"Invalid response for AuthRootResponse: {expected_details}"
    )
    assert SECRET not in caplog.text
