"""Test the script that records live API responses."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, Iterator
import itertools
import json
from pathlib import Path
import re
from typing import Any

from aiohttp import ClientSession
from aiointercept import CallbackResult, aiointercept
import pytest
import record_fixtures as rf
from yarl import URL

from aiortm.client import REST_URL, Auth

from .util import load_fixture

API_KEY = "real-api-key-123"
SHARED_SECRET = "real-shared-secret"
TOKEN = "real-token-abcdef"
NEW_TOKEN = "real-new-token-987"
FROB = "real-frob-555"
USER = {"id": "7654321", "username": "martinuser", "fullname": "Private Person"}
RUN_PREFIX = "aiortm-recording-20270101T000000"
PUSH_URL = "https://private.example.net/secret-hook"
REST_PATTERN = re.compile(rf"^{re.escape(REST_URL)}")


def make_sanitizer(own_values: set[str] | None = None) -> rf.Sanitizer:
    """Return a sanitizer with the test secrets."""
    secrets = rf.Secrets(
        api_key=API_KEY,
        shared_secret=SHARED_SECRET,
        token=TOKEN,
        frobs=[FROB],
    )
    return rf.Sanitizer(secrets, RUN_PREFIX, own_values or set())


def clean_all(
    sanitizer: rf.Sanitizer,
    *responses: dict[str, Any],
) -> list[dict[str, Any]]:
    """Collect the private values of all responses, then clean each one."""
    for response in responses:
        sanitizer.collect(response)
    return [sanitizer.clean(response) for response in responses]


async def test_sign_is_the_same_as_aiortm(session: ClientSession) -> None:
    """Test that the script signs a request as aiortm does."""
    params = {"method": "rtm.test.echo", "api_key": API_KEY, "b": "2", "a": "1"}
    auth = Auth(client_session=session, api_key=API_KEY, shared_secret=SHARED_SECRET)

    assert rf.sign(SHARED_SECRET, params) == auth._sign_request(params)


def test_sanitizer_replaces_secrets_and_user() -> None:
    """Test that the secrets and the user get fixed values."""
    response = {
        "stat": "ok",
        "auth": {"token": TOKEN, "perms": "delete", "user": dict(USER)},
    }

    (cleaned,) = clean_all(make_sanitizer(), response)

    assert cleaned == {
        "stat": "ok",
        "auth": {
            "token": "test-token",
            "perms": "delete",
            "user": {
                "id": "1234567",
                "username": "johnsmith",
                "fullname": "John Smith",
            },
        },
    }


def test_sanitizer_replaces_private_text() -> None:
    """Test that account text is replaced and own text is kept."""
    response = {
        "stat": "ok",
        "lists": {
            "list": [
                {"id": "100", "name": "Inbox", "filter": ""},
                {"id": "101", "name": "Secret plans", "filter": ""},
                {"id": "102", "name": f"{RUN_PREFIX} list", "filter": ""},
                {"id": "103", "name": "Smart", "filter": 'list:"Secret plans"'},
            ],
        },
    }

    (cleaned,) = clean_all(make_sanitizer(), response)

    names = [item["name"] for item in cleaned["lists"]["list"]]
    assert names == ["Inbox", "Name 1", "aiortm-recording list", "Name 2"]
    assert cleaned["lists"]["list"][3]["filter"] == "Filter 1"
    assert "Secret plans" not in json.dumps(cleaned)


def test_sanitizer_replaces_whole_words_only() -> None:
    """Test that private text inside a longer word is kept."""
    lists = {"stat": "ok", "list": {"id": "5", "name": "Work"}}
    other = {"stat": "ok", "a": "Network", "b": "Work items"}

    _, cleaned = clean_all(make_sanitizer(), lists, other)

    assert cleaned == {"stat": "ok", "a": "Network", "b": "Name 1 items"}


def test_sanitizer_replaces_private_text_in_other_keys() -> None:
    """Test that a private value is replaced in text of a key that is not private."""
    lists = {"stat": "ok", "list": {"id": "5", "name": "Secret plans"}}
    other = {"stat": "ok", "other": "Moved to Secret plans", "source": f"api:{API_KEY}"}

    _, cleaned = clean_all(make_sanitizer(), lists, other)

    assert cleaned == {
        "stat": "ok",
        "other": "Moved to Name 1",
        "source": "api:test-api-key",
    }


def test_sanitizer_ids() -> None:
    """Test that ids get the same fake value in each response."""
    first = {
        "stat": "ok",
        "list": {
            "id": "48730705",
            "taskseries": {"id": "493137362", "location_id": "", "task": {"id": 7}},
        },
        "transaction": {"id": "12345", "undoable": "0"},
    }
    second = {"stat": "ok", "tasks": {"rev": "abc12def", "list": [{"id": "48730705"}]}}

    cleaned_first, cleaned_second = clean_all(make_sanitizer(), first, second)

    list_id = cleaned_first["list"]["id"]
    assert list_id != "48730705"
    assert len(list_id) == len("48730705")
    assert cleaned_second["tasks"]["list"][0]["id"] == list_id
    assert cleaned_first["list"]["taskseries"]["location_id"] == ""
    assert isinstance(cleaned_first["list"]["taskseries"]["task"]["id"], int)
    assert cleaned_first["transaction"]["undoable"] == "0"
    rev = cleaned_second["tasks"]["rev"]
    assert len(rev) == len("abc12def")
    assert rev != "abc12def"


def test_sanitizer_notes_and_rrule() -> None:
    """Test that note text is private and the recurrence rule is public."""
    response = {
        "stat": "ok",
        "list": {
            "taskseries": {
                "rrule": {"every": "1", "$t": "FREQ=WEEKLY;INTERVAL=1"},
                "notes": {
                    "note": [
                        {"title": "Private title", "$t": "Private body"},
                        {"title": f"{RUN_PREFIX} note", "$t": f"{RUN_PREFIX} text"},
                    ],
                },
            },
        },
    }

    (cleaned,) = clean_all(make_sanitizer(), response)

    series = cleaned["list"]["taskseries"]
    assert series["rrule"]["$t"] == "FREQ=WEEKLY;INTERVAL=1"
    assert series["notes"]["note"] == [
        {"title": "Title 1", "$t": "T 1"},
        {"title": "aiortm-recording note", "$t": "aiortm-recording text"},
    ]


def test_sanitizer_public_and_fixed_values() -> None:
    """Test the public responses, the fixed values and the number values."""
    timezones = {
        "stat": "ok",
        "timezones": {"timezone": [{"id": "216", "name": "Europe/Stockholm"}]},
    }
    settings = {"stat": "ok", "settings": {"timezone": "Europe/Oslo"}}
    locations = {
        "stat": "ok",
        "locations": {
            "location": {
                "name": "Home",
                "latitude": 59.1,
                "longitude": "18.2",
                "address": "Private street 1",
                "viewable": "1",
            },
        },
    }

    cleaned_timezones, cleaned_settings, cleaned_locations = clean_all(
        make_sanitizer(),
        timezones,
        settings,
        locations,
    )

    assert cleaned_timezones["timezones"]["timezone"][0]["name"] == "Europe/Stockholm"
    assert cleaned_settings["settings"]["timezone"] == "UTC"
    location = cleaned_locations["locations"]["location"]
    assert location["latitude"] == 0
    assert isinstance(location["latitude"], float)
    assert location["longitude"] == "0.000000"
    assert location["address"] == "Address 1"
    assert location["viewable"] == "1"


def test_sanitizer_own_values() -> None:
    """Test that values that the run sent are kept."""
    response = {"stat": "ok", "task": {"url": "https://example.com/aiortm"}}

    (cleaned,) = clean_all(make_sanitizer({"https://example.com/aiortm"}), response)

    assert cleaned == response


def test_sensitive_values() -> None:
    """Test that the sensitive values hold the secrets and the private values."""
    sanitizer = make_sanitizer()
    clean_all(
        sanitizer,
        {"stat": "ok", "auth": {"user": dict(USER)}},
        {"stat": "ok", "list": {"name": "Secret plans"}},
    )

    assert sanitizer.sensitive_values() == {
        API_KEY: False,
        SHARED_SECRET: False,
        TOKEN: False,
        FROB: False,
        "Secret plans": True,
        **dict.fromkeys(USER.values(), True),
    }


@pytest.mark.parametrize(
    ("text", "values", "expected"),
    [
        ('{"a": "x real-api-key-123 y"}', {API_KEY: False}, 1),
        ('{"a": "xreal-api-key-123y"}', {API_KEY: False}, 1),
        ('{"a": "nothing"}', {API_KEY: False}, 0),
        ('{"name": "Bob"}', {"Bob": True}, 1),
        ('{"a": "Bob"}', {"Bob": True}, 0),
        ('{"name": "Bobby"}', {"Bob": True}, 0),
        ('{"stat": "ok", "tag": "x"}', {"ok": True}, 0),
        ('{"stat": "x", "tag": "ok"}', {"ok": True}, 1),
        ('{"id": "7654321"}', {"7654321": True}, 1),
        ('{"id": 7654321}', {"7654321": True}, 1),
        ('{"position": "7654321"}', {"7654321": True}, 0),
        ('{"a": "17654321"}', {"7654321": True}, 0),
        ('{"a": "My Work list"}', {"Work": True}, 1),
        ('{"a": "Network"}', {"Work": True}, 0),
        ('{"a": "Say \\"hi\\" now"}', {'"hi"': True}, 1),
        ("report with Bob in it", {"Bob": True}, 0),
        ("report with Bobby Smith in it", {"Bobby Smith": True}, 1),
        ("report with Bobby", {"Bob": True}, 0),
        ("report 7654321", {"7654321": True}, 1),
    ],
)
def test_find_leaks(text: str, values: dict[str, bool], expected: int) -> None:
    """Test the leak check."""
    leaks = rf.find_leaks(text, values)

    assert len(leaks) == expected
    for leak in leaks:
        for value in values:
            assert value not in leak


def test_check_model() -> None:
    """Test the model check of a response."""
    data = json.loads(load_fixture("tasks/get_list.json"))["rsp"]
    data_copy = json.loads(json.dumps(data))

    assert rf.check_model("rtm.tasks.getList", data) == "TasksResponse: pass"
    assert data == data_copy
    assert rf.check_model("rtm.tasks.postpone", {"stat": "ok"}).startswith(
        "TaskModifiedResponse: FAIL (MissingField, field transaction",
    )
    auth = json.loads(load_fixture("auth/check_token.json"))["rsp"]
    assert rf.check_model("rtm.auth.checkToken", auth) == "AuthRootResponse: pass"
    assert rf.check_model("rtm.test.echo", {"stat": "ok"}) == "no aiortm model"
    assert rf.check_model("rtm.test.echo", None) == "no JSON rsp object"
    error = {"stat": "fail", "err": {"code": "112", "msg": "Method not found"}}
    assert rf.check_model("rtm.test.echo", error) == "BaseErrorResponse: pass"


def test_check_model_has_no_value() -> None:
    """Test that a failed model check does not show the field value."""
    data = {"stat": "ok", "timeline": {"secret": "private-value"}}

    result = rf.check_model("rtm.timelines.create", data)

    assert result.startswith("TimelineResponse: FAIL")
    assert "private-value" not in result


def test_extract_method_names() -> None:
    """Test that the method names are found in any shape."""
    data = {
        "stat": "ok",
        "methods": {"method": ["rtm.test.echo", {"name": "rtm.tasks.notes.add"}]},
        "other": "rtm",
    }

    assert rf.extract_method_names(data) == {"rtm.test.echo", "rtm.tasks.notes.add"}
    assert rf.extract_method_names(None) == set()


@pytest.fixture(name="mock_response")
async def mock_response_fixture() -> AsyncGenerator[aiointercept]:
    """Provide a mocker for aiohttp responses."""
    async with aiointercept(mock_external_urls=True) as mock_response_:
        yield mock_response_


async def test_recorder(mock_response: aiointercept, tmp_path: Path) -> None:
    """Test that the recorder signs, waits, saves and filters the parameters."""
    sleeps: list[float] = []
    clock = itertools.count(100.0, 0.5)

    async def sleep(delay: float) -> None:
        sleeps.append(delay)

    requests: list[dict[str, str]] = []

    def callback(url: URL, **_: Any) -> CallbackResult:  # noqa: ANN401
        requests.append(dict(url.query))
        return CallbackResult(body='{"rsp": {"stat": "ok", "echo": "1"}}')

    mock_response.get(REST_PATTERN, callback=callback, repeat=True)
    secrets = rf.Secrets(api_key=API_KEY, shared_secret=SHARED_SECRET, token=TOKEN)
    async with ClientSession() as session:
        recorder = rf.Recorder(
            session,
            secrets,
            tmp_path,
            interval=1.1,
            sleep=sleep,
            clock=lambda: next(clock),
        )
        first = await recorder.call("test", "echo", "rtm.test.echo", name="x")
        second = await recorder.call("test", "echo", "rtm.test.echo", auth=False)

    assert first.ok
    assert first.params == {"name": "x"}
    assert second.name == "echo_2"
    assert sleeps == [pytest.approx(0.6)]
    assert requests[0]["auth_token"] == TOKEN
    assert "auth_token" not in requests[1]
    query = dict(requests[0])
    signature = query.pop("api_sig")
    assert signature == rf.sign(SHARED_SECRET, query)
    raw = tmp_path / "raw" / "test" / "echo.json"
    assert raw.read_text(encoding="utf-8") == '{"rsp": {"stat": "ok", "echo": "1"}}'
    assert (tmp_path / "raw" / "test" / "echo_2.json").exists()


@pytest.mark.parametrize(
    ("status", "body"),
    [
        (403, "forbidden"),
        (429, "slow down"),
        (503, "busy"),
        (200, "\n<!DOCTYPE html><title>Are you a robot?</title>"),
        (200, "<html><body>Are you a robot?</body></html>"),
    ],
)
async def test_recorder_blocked(
    mock_response: aiointercept,
    tmp_path: Path,
    status: int,
    body: str,
) -> None:
    """Test that a response that shows a block stops the run."""
    mock_response.get(REST_PATTERN, status=status, body=body)
    secrets = rf.Secrets(api_key=API_KEY, shared_secret=SHARED_SECRET, token=TOKEN)
    async with ClientSession() as session:
        recorder = rf.Recorder(session, secrets, tmp_path, interval=0)
        with pytest.raises(rf.RequestBlockedError):
            await recorder.call("test", "echo", "rtm.test.echo")


async def test_recorder_server_error(
    mock_response: aiointercept,
    tmp_path: Path,
) -> None:
    """Test that a server error that is not a block is recorded."""
    mock_response.get(REST_PATTERN, status=502, body="<html>Bad gateway</html>")
    secrets = rf.Secrets(api_key=API_KEY, shared_secret=SHARED_SECRET, token=TOKEN)
    async with ClientSession() as session:
        recorder = rf.Recorder(session, secrets, tmp_path, interval=0)
        recording = await recorder.call("test", "echo", "rtm.test.echo")

    assert recording.status == 502
    assert not recording.ok


AUTH = {"auth": {"token": TOKEN, "perms": "delete", "user": dict(USER)}}
FIXED_ANSWERS: dict[str, dict[str, Any]] = {
    "rtm.auth.getFrob": {"frob": FROB},
    "rtm.auth.getToken": AUTH,
    "rtm.auth.checkToken": AUTH,
    "rtm.time.convert": {"time": {"timezone": "UTC", "$t": "2027-01-01T00:00:00"}},
    "rtm.reflection.getMethods": {
        "methods": {"method": ["rtm.test.echo", "rtm.new.method"]},
    },
    "rtm.lists.getList": {"lists": {"list": [{"id": "1000", "name": "Private list"}]}},
    "rtm.settings.getList": {
        "settings": {"timezone": "Europe/Oslo", "defaultlist": "1000"},
    },
    "rtm.locations.getList": {
        "locations": {"location": {"id": "77", "name": "Private home"}},
    },
}
CREATED_KEYS = {
    "rtm.contacts.add": "contact",
    "rtm.groups.add": "group",
    "rtm.push.subscribe": "subscription",
    "rtm.scripts.add": "script",
}


class FakeRTM:
    """Represent a fake RTM API that answers each method with a minimal shape.

    The fake keeps the added tasks, so that the cleanup can be checked.
    """

    def __init__(
        self,
        *,
        hidden_next_task: bool = False,
        foreign_task: bool = False,
    ) -> None:
        """Set up the fake API.

        With hidden_next_task, the first rtm.tasks.complete adds a task
        that is not in the response, as a recurring task can.
        """
        self.calls: list[dict[str, str]] = []
        self.tasks: dict[str, dict[str, dict[str, Any]]] = {}
        self._hidden_next_task = hidden_next_task
        self._foreign_task = foreign_task
        self.refuse_deletes = False
        self._ids: Iterator[int] = itertools.count(900001)

    def _new_id(self) -> str:
        return str(next(self._ids))

    def _add_series(self, list_id: str, name: str) -> dict[str, Any]:
        series = {
            "id": self._new_id(),
            "name": name,
            "source": f"api:{API_KEY}",
            "task": [{"id": self._new_id(), "deleted": ""}],
        }
        self.tasks.setdefault(list_id, {})[series["id"]] = series
        return series

    def _task_method(self, method: str, query: dict[str, str]) -> dict[str, Any]:
        list_id = query.get("list_id") or query.get("from_list_id", "")
        if method == "rtm.tasks.add":
            if self._foreign_task:
                self._foreign_task = False
                self._add_series(list_id, "Task from another app")
            series = self._add_series(list_id, query["name"])
            return {"id": list_id, "taskseries": series}
        series_id = query.get("taskseries_id", "")
        series = self.tasks.get(list_id, {}).get(series_id)
        if series is None:
            series = {"id": series_id, "task": [{"id": query.get("task_id")}]}
        if method == "rtm.tasks.delete":
            self.tasks.get(list_id, {}).pop(series_id, None)
        elif method == "rtm.tasks.moveTo":
            self.tasks.get(list_id, {}).pop(series_id, None)
            list_id = query["to_list_id"]
            self.tasks.setdefault(list_id, {})[series_id] = series
        elif method == "rtm.tasks.complete" and self._hidden_next_task:
            self._hidden_next_task = False
            self._add_series(list_id, str(series.get("name")))
        return {"id": list_id, "taskseries": series}

    def _get_list(self, query: dict[str, str]) -> dict[str, Any]:
        if list_id := query.get("list_id"):
            task_list: dict[str, Any] = {"id": list_id}
            if series := list(self.tasks.get(list_id, {}).values()):
                task_list["taskseries"] = series
            return {"tasks": {"rev": "abc123", "list": [task_list]}}
        private_task = {"id": "5000", "name": "Private task", "task": {"id": "5001"}}
        lists = [{"id": "1000", "taskseries": [private_task]}]
        return {"tasks": {"rev": "abc123", "list": lists}}

    def answer(self, query: dict[str, str]) -> dict[str, Any]:  # noqa: PLR0911
        """Return the rsp object for a request."""
        method = query["method"]
        if method in FIXED_ANSWERS:
            return FIXED_ANSWERS[method]
        transaction = {"transaction": {"id": self._new_id(), "undoable": "1"}}
        group = method.split(".")[1]
        if method == "rtm.timelines.create":
            return {"timeline": self._new_id()}
        if method == "rtm.tasks.getList":
            return self._get_list(query)
        if method.startswith("rtm.tasks.notes."):
            note_id = query.get("note_id") or self._new_id()
            return {"note": {"id": note_id}} | transaction
        if group == "tasks":
            return {"list": self._task_method(method, query)} | transaction
        if group == "lists" and method != "rtm.lists.setDefaultList":
            list_id = query.get("list_id") or self._new_id()
            new_list = {"id": list_id, "name": query.get("name", "")}
            return {"list": new_list} | transaction
        if method in CREATED_KEYS:
            return {CREATED_KEYS[method]: {"id": self._new_id()}} | transaction
        return transaction

    def callback(self, url: URL, **_: Any) -> CallbackResult:  # noqa: ANN401
        """Answer a request."""
        query = dict(url.query)
        self.calls.append(query)
        if self.refuse_deletes and query["method"] == "rtm.lists.delete":
            fail = {"stat": "fail", "err": {"code": "320", "msg": "list_id invalid"}}
            return CallbackResult(body=json.dumps({"rsp": fail}))
        rsp = {"stat": "ok"} | self.answer(query)
        return CallbackResult(body=json.dumps({"rsp": rsp}))


@pytest.fixture(name="fake_rtm")
def fake_rtm_fixture(mock_response: aiointercept) -> FakeRTM:
    """Provide a fake RTM API."""
    fake = FakeRTM()
    mock_response.get(REST_PATTERN, callback=fake.callback, repeat=True)
    return fake


@pytest.fixture(name="credentials_file")
def credentials_file_fixture(tmp_path: Path) -> Path:
    """Provide a credentials file without a token."""
    path = tmp_path / "credentials.json"
    path.write_text(json.dumps({"api_key": API_KEY, "secret": SHARED_SECRET}))
    return path


@pytest.fixture(autouse=True)
def no_interval(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove the wait between requests and the browser step."""
    monkeypatch.setattr(rf, "REQUEST_INTERVAL", 0)
    monkeypatch.setattr(rf, "CLEANUP_RETRY_DELAY", 0)
    monkeypatch.setattr(rf, "CLEANUP_BLOCKED_DELAY", 0)
    monkeypatch.setattr(rf.webbrowser, "open", lambda _url: True)
    monkeypatch.setattr("builtins.input", lambda _prompt="": "")


async def test_full_run(
    fake_rtm: FakeRTM,
    credentials_file: Path,
    tmp_path: Path,
) -> None:
    """Test a full run against the fake API."""
    output_dir = tmp_path / "recordings"
    options = rf.parse_args(
        [
            "--credentials-file",
            str(credentials_file),
            "--output-dir",
            str(output_dir),
            "--contact-username",
            "friend-user",
            "--set-default-list",
            "--push-url",
            PUSH_URL,
        ],
    )
    secrets = rf.Secrets(api_key=API_KEY, shared_secret=SHARED_SECRET)

    ctx = await rf.record(options, secrets)
    leaking = rf.write_outputs(ctx)

    assert ctx.error is None
    assert ctx.cleanup_failed == []
    assert leaking == []
    credentials = json.loads(credentials_file.read_text())  # noqa: ASYNC240
    assert credentials["token"] == TOKEN
    methods = [call["method"] for call in fake_rtm.calls]
    # Every method of the RTM method list is called.
    assert set(methods) == rf.DOCUMENTED_METHODS
    # The cleanup restores the default list before it deletes the lists,
    # and deletes the tasks before the lists.
    cleanup = [
        (call["method"], call.get("list_id"))
        for call in fake_rtm.calls[methods.index("rtm.lists.setDefaultList") + 1 :]
    ]
    cleanup_methods = [method for method, _ in cleanup]
    assert "rtm.lists.setDefaultList" in cleanup_methods
    first_list_delete = cleanup_methods.index("rtm.lists.delete")
    assert cleanup_methods.index("rtm.lists.setDefaultList") < first_list_delete
    assert "rtm.tasks.delete" not in cleanup_methods[first_list_delete:]
    assert ("rtm.lists.setDefaultList", "1000") in cleanup

    sanitized = list((output_dir / "sanitized").rglob("*.json"))
    assert sanitized
    for path in sanitized:
        text = path.read_text(encoding="utf-8")
        for value in (API_KEY, SHARED_SECRET, TOKEN, FROB, *USER.values()):
            assert value not in text, path
        private = ("Private list", "Private task", "Private home", "Europe/Oslo")
        for value in (*private, PUSH_URL):
            assert value not in text, path
    report = (output_dir / "report.md").read_text(encoding="utf-8")
    assert "| tasks/get_list_empty | rtm.tasks.getList |" in report
    assert "Not called in this run:\n- rtm.new.method\n" in report
    assert "In rtm.reflection.getMethods but not documented:" in report
    assert "All created data was deleted." in report
    assert API_KEY not in report
    assert "friend-user" not in report
    assert PUSH_URL not in report
    assert not any(fake_rtm.tasks.values())


async def test_run_stops_and_cleans_up(
    mock_response: aiointercept,
    credentials_file: Path,
    tmp_path: Path,
) -> None:
    """Test that a stopped run still deletes the created data and writes a report."""
    fake = FakeRTM()

    def callback(url: URL, **kwargs: Any) -> CallbackResult:  # noqa: ANN401
        if dict(url.query)["method"] == "rtm.tasks.setName":
            return CallbackResult(status=503, body="busy")
        return fake.callback(url, **kwargs)

    mock_response.get(REST_PATTERN, callback=callback, repeat=True)
    output_dir = tmp_path / "recordings"
    options = rf.parse_args(
        [
            "--credentials-file",
            str(credentials_file),
            "--output-dir",
            str(output_dir),
            "--group",
            "tasks",
            "--skip-auth-flow",
        ],
    )
    secrets = rf.Secrets(api_key=API_KEY, shared_secret=SHARED_SECRET, token=TOKEN)

    ctx = await rf.record(options, secrets)
    rf.write_outputs(ctx)

    assert ctx.error is not None
    assert ctx.error.startswith("RequestBlockedError")
    assert ctx.cleanup_failed == []
    assert not ctx.cleanup
    assert "rtm.lists.delete" in [call["method"] for call in fake.calls[-3:]]
    report = (output_dir / "report.md").read_text(encoding="utf-8")
    assert "The run stopped early: RequestBlockedError" in report
    assert "The reflection group did not run" in report
    assert "rtm.auth.getFrob" in report  # Skipped.


async def test_blocked_cleanup_stops(
    credentials_file: Path,
    mock_response: aiointercept,
    tmp_path: Path,
) -> None:
    """Test that the cleanup stops when RTM continues to block the requests."""
    fake = FakeRTM()
    blocked: list[str] = []

    def callback(url: URL, **kwargs: Any) -> CallbackResult:  # noqa: ANN401
        method = dict(url.query)["method"]
        if blocked or method == "rtm.tasks.setName":
            blocked.append(method)
            return CallbackResult(status=403, body="forbidden")
        return fake.callback(url, **kwargs)

    mock_response.get(REST_PATTERN, callback=callback, repeat=True)
    options = rf.parse_args(
        [
            "--credentials-file",
            str(credentials_file),
            "--output-dir",
            str(tmp_path / "recordings"),
            "--group",
            "tasks",
            "--skip-auth-flow",
        ],
    )
    secrets = rf.Secrets(api_key=API_KEY, shared_secret=SHARED_SECRET, token=TOKEN)

    ctx = await rf.record(options, secrets)

    # The blocked call, then the attempts of the first cleanup action only.
    assert len(blocked) == 1 + rf.CLEANUP_ATTEMPTS
    assert len(ctx.cleanup_failed) > 1
    assert all(
        line.endswith("not deleted, RTM blocks the requests")
        for line in ctx.cleanup_failed
    )


def test_main_without_credentials(tmp_path: Path) -> None:
    """Test that main stops without a credentials file."""
    assert rf.main(["--credentials-file", str(tmp_path / "missing.json")]) == 1


@pytest.mark.parametrize(
    "content",
    ["not json", "[]", '{"api_key": "x"}'],
)
def test_load_credentials_invalid(tmp_path: Path, content: str) -> None:
    """Test that an invalid credentials file is refused."""
    path = tmp_path / "credentials.json"
    path.write_text(content)

    with pytest.raises(rf.RecorderError):
        rf.load_credentials(path)


def test_sanitizer_secrets_by_key() -> None:
    """Test that a token or a frob that the run does not know is replaced."""
    sanitizer = make_sanitizer()
    response = {"stat": "ok", "auth": {"token": "unknown-token-1"}, "frob": "f-22"}

    (cleaned,) = clean_all(sanitizer, response)

    assert cleaned == {
        "stat": "ok",
        "auth": {"token": "test-token"},
        "frob": "test-frob",
    }
    sensitive = sanitizer.sensitive_values()
    assert sensitive["unknown-token-1"] is False
    assert sensitive["f-22"] is False


@pytest.mark.parametrize("timezone", ["UTC", "Europe/Stockholm", "Europe/Oslo"])
def test_sanitizer_user_timezone(timezone: str) -> None:
    """Test that the time zone of the user does not change other files."""
    sanitizer = make_sanitizer({"UTC", "Europe/Stockholm"})
    settings = {"stat": "ok", "settings": {"timezone": timezone}}
    timezones = {
        "stat": "ok",
        "timezones": {"timezone": [{"name": "Europe/Oslo"}, {"name": "UTC"}]},
    }
    convert = {"stat": "ok", "time": {"timezone": "Europe/Stockholm", "$t": "x"}}

    cleaned = clean_all(sanitizer, settings, timezones, convert)

    assert cleaned == [
        {"stat": "ok", "settings": {"timezone": "UTC"}},
        timezones,
        convert,
    ]
    assert timezone not in sanitizer.sensitive_values()


def test_sanitizer_short_ids() -> None:
    """Test that a fake id is never a kept value or the fake of another id."""
    response = {
        "stat": "ok",
        "a": {"id": "5"},
        "b": {"id": "7"},
        "c": {"id": "1"},
        "d": {"id": "12"},
        "e": {"id": "13"},
    }

    (cleaned,) = clean_all(make_sanitizer(), response)

    fakes = [cleaned[key]["id"] for key in "abde"]
    assert cleaned["c"]["id"] == "1"
    assert len(set(fakes)) == 4
    assert not set(fakes) & {"0", "1", "5", "7", "12", "13"}


def test_save_token(tmp_path: Path) -> None:
    """Test that the token is added to the credentials file for the owner only."""
    path = tmp_path / "credentials.json"
    path.write_text(json.dumps({"api_key": API_KEY, "secret": SHARED_SECRET}))
    path.chmod(0o644)

    rf.save_token(path, TOKEN)

    assert json.loads(path.read_text())["token"] == TOKEN
    assert path.stat().st_mode & 0o777 == 0o600


def run_options(credentials_file: Path, tmp_path: Path, *args: str) -> rf.Options:
    """Return the options of a run without the auth flow."""
    return rf.parse_args(
        [
            "--credentials-file",
            str(credentials_file),
            "--output-dir",
            str(tmp_path / "recordings"),
            "--skip-auth-flow",
            *args,
        ],
    )


def token_secrets() -> rf.Secrets:
    """Return secrets with a token."""
    return rf.Secrets(api_key=API_KEY, shared_secret=SHARED_SECRET, token=TOKEN)


async def test_cleanup_deletes_hidden_task(
    mock_response: aiointercept,
    credentials_file: Path,
    tmp_path: Path,
) -> None:
    """Test that the cleanup finds a task of the run that it did not track."""
    fake = FakeRTM(hidden_next_task=True)
    mock_response.get(REST_PATTERN, callback=fake.callback, repeat=True)

    ctx = await rf.record(
        run_options(credentials_file, tmp_path, "--group", "tasks"),
        token_secrets(),
    )

    assert ctx.error is None
    assert ctx.cleanup_failed == []
    assert not any(fake.tasks.values())
    names = [item.name for item in ctx.rec.recordings if item.group == "cleanup"]
    assert any(name.startswith("sweep_task_") for name in names)


async def test_default_list_not_set(
    fake_rtm: FakeRTM,
    credentials_file: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that the default list is not changed if the account has none."""
    monkeypatch.setitem(
        FIXED_ANSWERS,
        "rtm.settings.getList",
        {"settings": {"timezone": "UTC", "defaultlist": ""}},
    )

    ctx = await rf.record(
        run_options(
            credentials_file,
            tmp_path,
            "--group",
            "lists",
            "--set-default-list",
        ),
        token_secrets(),
    )

    methods = [call["method"] for call in fake_rtm.calls]
    assert "rtm.lists.setDefaultList" not in methods
    assert any("setDefaultList" in item for item in ctx.skipped)
    assert ctx.cleanup_failed == []


async def test_smart_list_deleted_by_cleanup(
    mock_response: aiointercept,
    credentials_file: Path,
    tmp_path: Path,
) -> None:
    """Test that the cleanup deletes the Smart List if the first delete fails."""
    fake = FakeRTM()
    refused: list[str] = []

    def callback(url: URL, **kwargs: Any) -> CallbackResult:  # noqa: ANN401
        query = dict(url.query)
        if query["method"] == "rtm.lists.delete" and not refused:
            refused.append(query["list_id"])
            fail = {"stat": "fail", "err": {"code": "320", "msg": "list_id invalid"}}
            return CallbackResult(body=json.dumps({"rsp": fail}))
        return fake.callback(url, **kwargs)

    mock_response.get(REST_PATTERN, callback=callback, repeat=True)

    ctx = await rf.record(
        run_options(credentials_file, tmp_path, "--group", "lists"),
        token_secrets(),
    )

    deleted = [
        call["list_id"] for call in fake.calls if call["method"] == "rtm.lists.delete"
    ]
    assert refused[0] in deleted
    assert ctx.cleanup_failed == []
    assert not ctx.cleanup


async def test_keep_data(
    fake_rtm: FakeRTM,
    credentials_file: Path,
    tmp_path: Path,
) -> None:
    """Test that --keep-data deletes nothing and lists the kept data."""
    ctx = await rf.record(
        run_options(credentials_file, tmp_path, "--group", "lists", "--keep-data"),
        token_secrets(),
    )

    methods = [call["method"] for call in fake_rtm.calls]
    assert methods.count("rtm.lists.delete") == 1  # The Smart List of the scenario.
    assert ctx.cleanup_failed
    assert all(item.endswith("kept (--keep-data)") for item in ctx.cleanup_failed)


async def test_keep_data_keeps_other_entries(
    mock_response: aiointercept,
    credentials_file: Path,
    tmp_path: Path,
) -> None:
    """Test that --keep-data keeps the entries of data with unknown ids."""
    fake = FakeRTM()

    def callback(url: URL, **kwargs: Any) -> CallbackResult:  # noqa: ANN401
        if dict(url.query)["method"] == "rtm.scripts.add":
            body = {"rsp": {"stat": "ok", "scripts": {"script": {"id": "9"}}}}
            return CallbackResult(body=json.dumps(body))
        return fake.callback(url, **kwargs)

    mock_response.get(REST_PATTERN, callback=callback, repeat=True)

    ctx = await rf.record(
        run_options(
            credentials_file,
            tmp_path,
            "--group",
            "scripts",
            "--group",
            "lists",
            "--keep-data",
        ),
        token_secrets(),
    )

    assert ctx.cleanup_failed[0].startswith("scripts/add: unexpected response")
    assert ctx.cleanup_failed[1].endswith("kept (--keep-data)")


async def test_interrupted_run(
    fake_rtm: FakeRTM,
    credentials_file: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that an interrupted run deletes the data and writes the report."""

    async def interrupt(_ctx: rf.Context) -> None:
        raise asyncio.CancelledError

    monkeypatch.setitem(rf.SCENARIOS, "tasks", interrupt)

    ctx = await rf.record(
        run_options(credentials_file, tmp_path, "--group", "tasks"),
        token_secrets(),
    )
    rf.write_outputs(ctx)

    assert ctx.error == "interrupted"
    assert ctx.cleanup_failed == []
    assert "rtm.lists.delete" in [call["method"] for call in fake_rtm.calls]
    report = (tmp_path / "recordings" / "report.md").read_text(encoding="utf-8")
    assert "The run stopped early: interrupted" in report


@pytest.mark.usefixtures("fake_rtm")
async def test_auth_flow_with_token_in_file(tmp_path: Path) -> None:
    """Test that a new token from the auth flow is kept out of the files."""
    credentials_file = tmp_path / "credentials.json"
    credentials = {"api_key": API_KEY, "secret": SHARED_SECRET, "token": NEW_TOKEN}
    credentials_file.write_text(json.dumps(credentials))
    options = rf.parse_args(
        [
            "--credentials-file",
            str(credentials_file),
            "--output-dir",
            str(tmp_path / "recordings"),
            "--group",
            "basic",
            "--auth-flow",
        ],
    )
    secrets = rf.Secrets(api_key=API_KEY, shared_secret=SHARED_SECRET, token=NEW_TOKEN)

    ctx = await rf.record(options, secrets)
    leaking = rf.write_outputs(ctx)

    assert ctx.error is None
    assert leaking == []
    assert TOKEN in secrets.extra_tokens
    assert json.loads(credentials_file.read_text())["token"] == NEW_TOKEN
    raw_dir = tmp_path / "recordings" / "raw"
    assert raw_dir.stat().st_mode & 0o777 == 0o700
    for path in (tmp_path / "recordings" / "sanitized").rglob("*.json"):
        assert TOKEN not in path.read_text(encoding="utf-8")


def test_sanitizer_keeps_short_values() -> None:
    """Test that a short private name does not change other values."""
    lists = {"stat": "ok", "list": {"id": "5", "name": "N"}}
    task = {"stat": "ok", "task": {"priority": "N", "source": "js"}}

    _, cleaned = clean_all(make_sanitizer(), lists, task)

    assert cleaned == task


def test_sanitizer_echo_and_other_app_source() -> None:
    """Test that echoed request secrets and other app keys are replaced."""
    echo = {
        "stat": "ok",
        "api_key": API_KEY,
        "api_sig": "0123456789abcdef0123456789abcdef",
        "auth_token": TOKEN,
        "source": "api:0123456789abcdef0123456789abcdef",
    }

    (cleaned,) = clean_all(make_sanitizer(), echo)

    assert cleaned == {
        "stat": "ok",
        "api_key": "test-api-key",
        "api_sig": "test-signature",
        "auth_token": "test-token",
        "source": "api:other-api-key",
    }


def test_find_leaks_skips_public_values() -> None:
    """Test that a private word in a public value is not a leak."""
    text = json.dumps({"rsp": {"methods": {"method": ["rtm.tasks.notes.add"]}}})

    assert rf.find_leaks(text, {"notes": True}) == []
    assert rf.find_leaks(text, {"notes": False}) != []


def test_next_task() -> None:
    """Test that the next task of a recurring task is found by its state."""
    recurring = rf.TaskRef("1", "2", "30")
    data = {
        "stat": "ok",
        "list": {
            "id": "1",
            "taskseries": {
                "id": "2",
                "task": [
                    {"id": "31", "completed": ""},
                    {"id": "30", "completed": "2027-01-01T00:00:00Z"},
                ],
            },
        },
    }
    completed = rf.Recording("tasks", "c", "rtm.tasks.complete", {}, 200, "", data)

    assert rf._next_task(completed, recurring) == rf.TaskRef("1", "2", "31")
    data["list"]["taskseries"]["task"] = [{"id": "30", "completed": "x"}]
    assert rf._next_task(completed, recurring) is None


async def test_sweep_keeps_task_of_other_app(
    mock_response: aiointercept,
    credentials_file: Path,
    tmp_path: Path,
) -> None:
    """Test that the sweep never deletes a task that the run did not create."""
    fake = FakeRTM(foreign_task=True)
    mock_response.get(REST_PATTERN, callback=fake.callback, repeat=True)

    ctx = await rf.record(
        run_options(credentials_file, tmp_path, "--group", "tasks"),
        token_secrets(),
    )

    remaining = [
        series["name"] for tasks in fake.tasks.values() for series in tasks.values()
    ]
    assert remaining == ["Task from another app"]
    assert len(ctx.cleanup_failed) == 2
    assert "not created by the run, kept" in ctx.cleanup_failed[0]
    kept_list = next(iter(fake.tasks))
    assert ctx.cleanup_failed[1] == (
        f"list {kept_list}: not deleted, it holds a task that the run did not create"
    )
    deleted = [
        call["list_id"] for call in fake.calls if call["method"] == "rtm.lists.delete"
    ]
    assert kept_list not in deleted


async def test_cleanup_goes_on_after_error(
    fake_rtm: FakeRTM,
    credentials_file: Path,
    tmp_path: Path,
) -> None:
    """Test that an error in one cleanup action does not stop the others."""
    options = run_options(credentials_file, tmp_path, "--group", "lists")
    async with ClientSession() as session:
        rec = rf.Recorder(session, token_secrets(), options.output_dir)
        ctx = rf.Context(rec=rec, options=options, run_prefix=RUN_PREFIX)
        ctx.timeline = "1"

        async def broken() -> None:
            raise UnicodeDecodeError("utf-8", b"", 0, 1, "bad")

        rf._cleanup_list(ctx, "900001")
        ctx.on_cleanup("broken", broken)

        failed = await rf.run_cleanup(ctx)

    assert failed == ["broken: UnicodeDecodeError"]
    methods = [call["method"] for call in fake_rtm.calls]
    assert methods == ["rtm.tasks.getList", "rtm.lists.delete"]


async def test_group_error_does_not_stop_run(
    fake_rtm: FakeRTM,
    credentials_file: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that an unexpected response shape stops only its group."""

    async def broken(_ctx: rf.Context) -> None:
        raise KeyError("list")

    monkeypatch.setitem(rf.SCENARIOS, "scripts", broken)

    ctx = await rf.record(
        run_options(
            credentials_file,
            tmp_path,
            "--group",
            "scripts",
            "--group",
            "push",
        ),
        token_secrets(),
    )
    rf.write_outputs(ctx)

    assert ctx.error is None
    assert ctx.group_errors == ["scripts: KeyError"]
    assert "rtm.push.getTopics" in [call["method"] for call in fake_rtm.calls]
    report = (tmp_path / "recordings" / "report.md").read_text(encoding="utf-8")
    assert "A group stopped early (see the console): scripts: KeyError" in report


def test_main_exit_code_and_report(
    fake_rtm: FakeRTM,
    credentials_file: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that main writes the report and fails if data was not deleted."""
    monkeypatch.setitem(
        FIXED_ANSWERS,
        "rtm.tags.getList",
        {"tags": {"tag": [{"name": "notes"}]}},
    )
    output_dir = tmp_path / "recordings"
    args = [
        "--credentials-file",
        str(credentials_file),
        "--output-dir",
        str(output_dir),
        "--group",
        "basic",
        "--group",
        "reflection",
    ]

    assert rf.main(args) == 0
    report = (output_dir / "report.md").read_text(encoding="utf-8")
    assert "line removed" not in report
    assert (output_dir / "sanitized" / "reflection" / "get_methods.json").exists()

    fake_rtm.refuse_deletes = True
    assert rf.main([*args, "--group", "lists"]) == 1
    report = (output_dir / "report.md").read_text(encoding="utf-8")
    assert "- NOT DELETED: " in report


async def test_unexpected_create_response(
    mock_response: aiointercept,
    credentials_file: Path,
    tmp_path: Path,
) -> None:
    """Test that a create with an unexpected response is in the report."""
    fake = FakeRTM()

    def callback(url: URL, **kwargs: Any) -> CallbackResult:  # noqa: ANN401
        if dict(url.query)["method"] == "rtm.scripts.add":
            fake.calls.append(dict(url.query))
            body = {"rsp": {"stat": "ok", "scripts": {"script": {"id": "9"}}}}
            return CallbackResult(body=json.dumps(body))
        return fake.callback(url, **kwargs)

    mock_response.get(REST_PATTERN, callback=callback, repeat=True)

    ctx = await rf.record(
        run_options(credentials_file, tmp_path, "--group", "scripts"),
        token_secrets(),
    )

    assert ctx.cleanup_failed == [
        (
            "scripts/add: unexpected response of rtm.scripts.add, "
            "the created data may not be deleted"
        ),
    ]


async def test_tasks_need_scratch_list(
    fake_rtm: FakeRTM,
    credentials_file: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that the tasks group never runs without the scratch list."""

    async def broken(_ctx: rf.Context) -> None:
        raise KeyError("list")

    monkeypatch.setitem(rf.SCENARIOS, "lists", broken)

    ctx = await rf.record(
        run_options(credentials_file, tmp_path, "--group", "tasks"),
        token_secrets(),
    )

    assert ctx.error == "RecorderError: No scratch list: the lists group failed"
    methods = [call["method"] for call in fake_rtm.calls]
    assert "rtm.tasks.add" not in methods
    # Only the sweep of a created list reads tasks, never all tasks.
    assert all(
        call.get("list_id")
        for call in fake_rtm.calls
        if call["method"] == "rtm.tasks.getList"
    )


async def test_sweep_deletes_task_of_run(
    mock_response: aiointercept,
    credentials_file: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that the sweep deletes a task of the run that has no cleanup action."""
    fake = FakeRTM()
    mock_response.get(REST_PATTERN, callback=fake.callback, repeat=True)
    # Without the cleanup action of each task, only the sweep can delete them.
    monkeypatch.setattr(rf, "_cleanup_task", lambda _ctx, _task: None)

    ctx = await rf.record(
        run_options(credentials_file, tmp_path, "--group", "tasks"),
        token_secrets(),
    )

    assert ctx.cleanup_failed == []
    assert not any(fake.tasks.values())


def test_sanitizer_account_data() -> None:
    """Test the private data of scripts, push, contacts, participants and notes."""
    responses = [
        {
            "stat": "ok",
            "scripts": {
                "script": [
                    {"id": "31", "name": "Weekly cleanup", "code": "rtm.secretStuff()"},
                    {"id": "32", "name": f"{RUN_PREFIX} script", "code": "'x';"},
                ],
            },
        },
        {
            "stat": "ok",
            "subscriptions": {
                "subscription": {
                    "id": "41",
                    "url": "https://hooks.example.org/private-path",
                    "filter": "tag:secretproject",
                },
            },
        },
        {
            "stat": "ok",
            "contacts": {
                "contact": {"id": "51", "fullname": "Jane Friend", "username": "janef"},
            },
        },
        {
            "stat": "ok",
            "list": {
                "taskseries": {
                    "name": "Call Jane Friend about secretproject",
                    "participants": {
                        "contact": {"id": "51", "fullname": "Jane Friend"},
                    },
                    "notes": {"note": {"title": "", "$t": "Door code 1234"}},
                },
            },
        },
    ]

    sanitizer = make_sanitizer({"'x';"})
    cleaned = clean_all(sanitizer, *responses)

    text = json.dumps(cleaned)
    for value in (
        "Weekly cleanup",
        "secretStuff",
        "hooks.example.org",
        "secretproject",
        "Jane Friend",
        "janef",
        "Door code",
    ):
        assert value not in text, value
    assert cleaned[0]["scripts"]["script"][1]["name"] == "aiortm-recording script"
    assert cleaned[1]["subscriptions"]["subscription"]["url"] == (
        "https://example.com/url-1"
    )
    assert (
        rf.find_leaks(json.dumps({"rsp": cleaned[3]}), sanitizer.sensitive_values())
        == []
    )


async def test_cleanup_interrupted(
    fake_rtm: FakeRTM,
    credentials_file: Path,
    tmp_path: Path,
) -> None:
    """Test that an interrupted cleanup lists the data that is left."""
    options = run_options(credentials_file, tmp_path)
    async with ClientSession() as session:
        rec = rf.Recorder(session, token_secrets(), options.output_dir)
        ctx = rf.Context(rec=rec, options=options, run_prefix=RUN_PREFIX)

        async def interrupted() -> None:
            raise asyncio.CancelledError

        async def never() -> None:
            raise AssertionError

        ctx.on_cleanup("list 1", never)
        ctx.on_cleanup("group", interrupted)

        failed = await rf.run_cleanup(ctx)

    assert failed == [
        "group: not deleted, the cleanup was interrupted",
        "list 1: not deleted, the cleanup was interrupted",
    ]
    assert fake_rtm.calls == []


async def test_create_call_without_response(
    mock_response: aiointercept,
    credentials_file: Path,
    tmp_path: Path,
) -> None:
    """Test that a create call without a response is in the report."""
    # aiointercept closes the connection: aiohttp raises a ClientError.
    fake = FakeRTM()
    mock_response.get(
        re.compile(rf"^{re.escape(REST_URL)}.*method=rtm\.groups\.add"),
        exception=True,
    )
    mock_response.get(
        re.compile(rf"^{re.escape(REST_URL)}(?!.*method=rtm\.groups\.add)"),
        callback=fake.callback,
        repeat=True,
    )
    options = run_options(
        credentials_file,
        tmp_path,
        "--group",
        "contacts",
        "--group",
        "push",
    )

    ctx = await rf.record(options, token_secrets())

    assert len(ctx.group_errors) == 1
    assert ctx.cleanup_failed == [
        (
            "rtm.groups.add: the call did not finish, look in the account for data "
            f"with the name prefix {ctx.run_prefix}"
        ),
    ]
    assert "rtm.push.getTopics" in [call["method"] for call in fake.calls]


@pytest.mark.parametrize("word", ["test", "recording", "John"])
def test_sanitizer_private_word_in_replacement(word: str) -> None:
    """Test that a private word does not change a replacement or the prefix."""
    sanitizer = make_sanitizer()
    tag = {"stat": "ok", "tags": {"tag": [word * 1 + "s" if len(word) < 4 else word]}}
    auth = {"stat": "ok", "auth": {"token": TOKEN, "user": dict(USER)}}
    own = {"stat": "ok", "list": {"name": f"{RUN_PREFIX} task 1", "x": f"{TOKEN} y"}}

    _, cleaned_auth, cleaned_own = clean_all(sanitizer, tag, auth, own)

    assert cleaned_own["list"] == {
        "name": "aiortm-recording task 1",
        "x": "test-token y",
    }
    sensitive = sanitizer.sensitive_values()
    for cleaned in (cleaned_auth, cleaned_own):
        assert rf.find_leaks(json.dumps({"rsp": cleaned}), sensitive) == []
