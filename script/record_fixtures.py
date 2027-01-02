"""Record live responses of the Remember The Milk API as test fixture candidates.

Run this script on your own computer, with your own RTM account.
The script calls the RTM API methods and saves each response:

- raw/: the response text as RTM sent it. Do not share these files.
- sanitized/: a cleaned copy of each response, the candidates for tests/fixtures/.
- report.md: the status of each call, the result of the aiortm model check
  and the RTM methods that the run did not call.

The script changes only data that it creates. All created data has the name
prefix "aiortm-recording-<timestamp>" and is deleted at the end of the run.

Example:
    uv run python script/record_fixtures.py --credentials-file credentials.json

"""

from __future__ import annotations

import argparse
import asyncio
from collections.abc import Awaitable, Callable, Iterator
import contextlib
import copy
from dataclasses import dataclass, field
from datetime import UTC, datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import threading
import time
import traceback
from typing import Any
import webbrowser

import aiohttp
from mashumaro.mixins.json import DataClassJSONMixin
from yarl import URL

from aiortm.client import AUTH_URL, REST_URL
from aiortm.model.auth import AuthRootResponse
from aiortm.model.contacts import (
    ContactAddResponse,
    ContactDeleteResponse,
    ContactsResponse,
)
from aiortm.model.lists import ListActionResponse, ListsResponse
from aiortm.model.response import BaseErrorResponse
from aiortm.model.tasks import (
    NoteDeleteResponse,
    NoteModifiedResponse,
    TaskModifiedResponse,
    TasksResponse,
)
from aiortm.model.timelines import TimelineResponse

# RTM allows 1 request each second, with a burst of 3. The script is slower,
# so that the run does not look like a bot that must be blocked.
REQUEST_INTERVAL = 5.0
CLEANUP_ATTEMPTS = 3
CLEANUP_RETRY_DELAY = 5.0
# The wait before the cleanup sends a request again after RTM blocked one.
CLEANUP_BLOCKED_DELAY = 60.0
RUN_PREFIX_BASE = "aiortm-recording"
OWN_TAG_PREFIX = "aiortmrec"
INVALID_ID = "1"

# The methods of the RTM method list (services/api/methods.rtm, 2026-12-27).
DOCUMENTED_METHODS = frozenset(
    {
        "rtm.auth.checkToken",
        "rtm.auth.getFrob",
        "rtm.auth.getToken",
        "rtm.contacts.add",
        "rtm.contacts.delete",
        "rtm.contacts.getList",
        "rtm.groups.add",
        "rtm.groups.addContact",
        "rtm.groups.delete",
        "rtm.groups.getList",
        "rtm.groups.removeContact",
        "rtm.lists.add",
        "rtm.lists.archive",
        "rtm.lists.delete",
        "rtm.lists.getList",
        "rtm.lists.setDefaultList",
        "rtm.lists.setName",
        "rtm.lists.unarchive",
        "rtm.locations.getList",
        "rtm.push.getSubscriptions",
        "rtm.push.getTopics",
        "rtm.push.subscribe",
        "rtm.push.unsubscribe",
        "rtm.reflection.getMethodInfo",
        "rtm.reflection.getMethods",
        "rtm.scripts.add",
        "rtm.scripts.delete",
        "rtm.scripts.getList",
        "rtm.scripts.run",
        "rtm.scripts.setCode",
        "rtm.scripts.setName",
        "rtm.settings.getList",
        "rtm.tags.getList",
        "rtm.tasks.add",
        "rtm.tasks.addTags",
        "rtm.tasks.complete",
        "rtm.tasks.delete",
        "rtm.tasks.getList",
        "rtm.tasks.movePriority",
        "rtm.tasks.moveTo",
        "rtm.tasks.notes.add",
        "rtm.tasks.notes.delete",
        "rtm.tasks.notes.edit",
        "rtm.tasks.postpone",
        "rtm.tasks.removeTags",
        "rtm.tasks.setDueDate",
        "rtm.tasks.setEstimate",
        "rtm.tasks.setLocation",
        "rtm.tasks.setName",
        "rtm.tasks.setParentTask",
        "rtm.tasks.setPriority",
        "rtm.tasks.setRecurrence",
        "rtm.tasks.setStartDate",
        "rtm.tasks.setTags",
        "rtm.tasks.setURL",
        "rtm.tasks.uncomplete",
        "rtm.test.echo",
        "rtm.test.login",
        "rtm.time.convert",
        "rtm.time.parse",
        "rtm.timelines.create",
        "rtm.timezones.getList",
        "rtm.transactions.undo",
    },
)
# The aiortm model that parses the response of each method.
# Methods without a wrapper in aiortm that return the same shape
# as a wrapped method are checked with the same model.
_TASK_METHODS = (
    "add",
    "addTags",
    "complete",
    "delete",
    "movePriority",
    "moveTo",
    "postpone",
    "removeTags",
    "setDueDate",
    "setEstimate",
    "setLocation",
    "setName",
    "setParentTask",
    "setPriority",
    "setRecurrence",
    "setStartDate",
    "setTags",
    "setURL",
    "uncomplete",
)
MODEL_FOR_METHOD: dict[str, type[DataClassJSONMixin]] = {
    "rtm.auth.checkToken": AuthRootResponse,
    "rtm.auth.getToken": AuthRootResponse,
    "rtm.contacts.add": ContactAddResponse,
    "rtm.contacts.delete": ContactDeleteResponse,
    "rtm.contacts.getList": ContactsResponse,
    "rtm.lists.add": ListActionResponse,
    "rtm.lists.archive": ListActionResponse,
    "rtm.lists.delete": ListActionResponse,
    "rtm.lists.getList": ListsResponse,
    "rtm.lists.setName": ListActionResponse,
    "rtm.lists.unarchive": ListActionResponse,
    "rtm.tasks.getList": TasksResponse,
    "rtm.tasks.notes.add": NoteModifiedResponse,
    "rtm.tasks.notes.delete": NoteDeleteResponse,
    "rtm.tasks.notes.edit": NoteModifiedResponse,
    "rtm.timelines.create": TimelineResponse,
} | {f"rtm.tasks.{name}": TaskModifiedResponse for name in _TASK_METHODS}

# Parameters that are never written to the report or the file names.
SECRET_PARAMS = frozenset({"api_key", "api_sig", "auth_token", "frob"})

# Keys that hold an id. The value is replaced with a fake value of the same form.
ID_KEYS = frozenset({"id", "rev", "defaultlist", "timeline"})
# Keys that hold text from the account. The value is replaced
# unless the run created it.
PRIVATE_KEYS = frozenset(
    {
        "$t",
        "address",
        "code",
        "contact",
        "email",
        "estimate",
        "filter",
        "fullname",
        "latitude",
        "longitude",
        "name",
        "tag",
        "timezone",
        "title",
        "url",
        "username",
        "zoom",
    },
)
# Keys that hold public text when they are not in a private key.
PUBLIC_DOLLAR_T_PARENTS = frozenset({"rrule", "time", "description", "response"})
# Top-level keys of a response that hold only public data.
PUBLIC_ROOTS = frozenset({"err", "method", "methods", "time", "timezones", "topics"})
# Values that tell nothing about the account.
NEUTRAL_VALUES = frozenset({"", "0", "1"})
# Names that RTM gives to the system lists.
PUBLIC_NAMES = frozenset({"All Tasks", "Inbox", "Sent"})
# Fixed values for private keys that need a value of a valid format.
# A text value gets the text, a number value gets the number.
FIXED_BY_KEY: dict[str, tuple[str, float]] = {
    "latitude": ("0.000000", 0.0),
    "longitude": ("0.000000", 0.0),
    "timezone": ("UTC", 0),
    "zoom": ("10", 10),
}
# Keys that hold a secret. The value is replaced by key and by value.
# RTM echoes the request parameters in rtm.test.echo.
SECRET_KEYS = frozenset({"api_key", "api_sig", "auth_token", "frob", "token"})
# Fixed values for the user, the same as in the fixtures of the tests.
FIXED_USER = {"id": "1234567", "username": "johnsmith", "fullname": "John Smith"}
FIXED_SECRETS = {
    "api_key": "test-api-key",
    "shared_secret": "test-secret",
    "token": "test-token",
    "auth_token": "test-token",
    "frob": "test-frob",
    "api_sig": "test-signature",
}
# A substring search for a shorter value gives too many false matches.
MIN_SUBSTRING_LENGTH = 4


class RecorderError(Exception):
    """Represent an error that stops the run."""


class RequestBlockedError(RecorderError):
    """Represent a response that shows that RTM blocks the requests."""


def is_blocked(status: int, text: str) -> bool:
    """Return True if RTM, or a bot protection in front of it, blocks requests.

    A bot protection can also send an HTML page with a success status.
    The other server errors are not a block, and are recorded.
    """
    if status in (403, 429, 503):
        return True
    start = text.lstrip()[:15].lower()
    return status < 500 and start.startswith(("<!doctype html", "<html"))


@dataclass
class Recording:
    """Represent one recorded API call."""

    group: str
    name: str
    method: str
    params: dict[str, str]
    status: int
    text: str
    data: dict[str, Any] | None
    note: str = ""

    @property
    def ok(self) -> bool:
        """Return True if RTM accepted the call."""
        return self.data is not None and self.data.get("stat") == "ok"


@dataclass
class Secrets:
    """Represent the values that must never be in a cleaned file."""

    api_key: str
    shared_secret: str
    token: str | None = None
    frobs: list[str] = field(default_factory=list)
    extra_tokens: list[str] = field(default_factory=list)

    def add_seen(self, key: str, value: str) -> None:
        """Add a token or a frob that a response holds."""
        if key in ("api_key", "api_sig"):
            # Replaced by key. The API key is known, a signature is not secret
            # in other text.
            return
        known = self.frobs if key == "frob" else self.extra_tokens
        if value not in (self.token, *known):
            known.append(value)

    def replacements(self) -> dict[str, str]:
        """Return each secret value with its fixed replacement."""
        values = {
            self.api_key: FIXED_SECRETS["api_key"],
            self.shared_secret: FIXED_SECRETS["shared_secret"],
        }
        if self.token:
            values[self.token] = FIXED_SECRETS["token"]
        for frob in self.frobs:
            values[frob] = FIXED_SECRETS["frob"]
        for token in self.extra_tokens:
            values[token] = FIXED_SECRETS["token"]
        return values


def sign(shared_secret: str, params: dict[str, str]) -> str:
    """Return the RTM signature of the parameters."""
    param_string = "".join(f"{key}{params[key]}" for key in sorted(params))
    return hashlib.md5(f"{shared_secret}{param_string}".encode()).hexdigest()  # noqa: S324


def as_list(value: Any) -> list[Any]:  # noqa: ANN401
    """Return the value as a list: RTM can send one item in place of a list."""
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return value
    return [value]


def first_task(data: dict[str, Any]) -> TaskRef:
    """Return the ids of the first task in a task change response."""
    task_list = data["list"]
    series = as_list(task_list.get("taskseries"))[0]
    task = as_list(series.get("task"))[-1]
    return TaskRef(str(task_list["id"]), str(series["id"]), str(task["id"]))


@dataclass
class TaskRef:
    """Represent the ids that a task method needs."""

    list_id: str
    taskseries_id: str
    task_id: str

    def params(self) -> dict[str, str]:
        """Return the ids as API parameters."""
        return {
            "list_id": self.list_id,
            "taskseries_id": self.taskseries_id,
            "task_id": self.task_id,
        }


class Recorder:
    """Call the API and save the raw responses."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        secrets: Secrets,
        output_dir: Path,
        *,
        interval: float | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Set up the recorder."""
        self._session = session
        self.secrets = secrets
        self._raw_dir = output_dir / "raw"
        self._interval = REQUEST_INTERVAL if interval is None else interval
        self.sleep = sleep
        self._clock = clock
        self._last_request: float | None = None
        self.recordings: list[Recording] = []
        self.called_methods: set[str] = set()
        self._names: set[tuple[str, str]] = set()
        # The write calls that got no response.
        self.unfinished: list[str] = []

    async def call(
        self,
        group: str,
        name: str,
        method: str,
        /,
        *,
        auth: bool = True,
        bad_signature: bool = False,
        note: str = "",
        **params: str | None,
    ) -> Recording:
        """Call an API method and save the response.

        A response with stat "fail" is recorded and returned, not raised.
        """
        return await self.call_params(
            group,
            name,
            method,
            params,
            auth=auth,
            bad_signature=bad_signature,
            note=note,
        )

    async def call_params(
        self,
        group: str,
        name: str,
        method: str,
        params: dict[str, str | None],
        *,
        auth: bool = True,
        bad_signature: bool = False,
        note: str = "",
    ) -> Recording:
        """Call an API method with a parameter dict and save the response."""
        call_params = {key: value for key, value in params.items() if value is not None}
        all_params = {"method": method, "api_key": self.secrets.api_key}
        if auth:
            if not self.secrets.token:
                raise RecorderError("No auth token: run the auth flow first")
            all_params["auth_token"] = self.secrets.token
        all_params |= call_params | {"format": "json"}
        signature = sign(self.secrets.shared_secret, all_params)
        if bad_signature:
            signature = "0" * len(signature)
        all_params["api_sig"] = signature

        await self._wait()
        try:
            async with self._session.get(REST_URL, params=all_params) as response:
                status = response.status
                text = await response.text()
        except BaseException:
            # RTM can have done a write call: the data that it made is not known.
            if "timeline" in call_params:
                self.unfinished.append(method)
            raise
        if is_blocked(status, text):
            raise RequestBlockedError(
                f"RTM blocked the request (HTTP {status}) for {method}",
            )

        try:
            decoded = json.loads(text)
        except ValueError:
            decoded = None
        data = decoded.get("rsp") if isinstance(decoded, dict) else None
        recording = Recording(
            group=group,
            name=self._unique_name(group, name),
            method=method,
            params={
                key: value
                for key, value in call_params.items()
                if key not in SECRET_PARAMS
            },
            status=status,
            text=text,
            data=data if isinstance(data, dict) else None,
            note=note,
        )
        self.recordings.append(recording)
        self.called_methods.add(method)
        self._save_raw(recording)
        result = "ok" if recording.ok else "FAIL"
        print(f"  {group}/{name}: {method} -> HTTP {status} {result}")
        return recording

    def _unique_name(self, group: str, name: str) -> str:
        """Return a name that no other recording of the group has."""
        unique = name
        number = 1
        while (group, unique) in self._names:
            number += 1
            unique = f"{name}_{number}"
        self._names.add((group, unique))
        return unique

    async def _wait(self) -> None:
        """Wait so that the requests stay below the rate limit."""
        now = self._clock()
        if self._last_request is not None:
            delay = self._last_request + self._interval - now
            if delay > 0:
                await self.sleep(delay)
        self._last_request = self._clock()

    def _save_raw(self, recording: Recording) -> None:
        """Save the response text as RTM sent it."""
        path = self._raw_dir / recording.group / f"{recording.name}.json"
        _private_dir(self._raw_dir)
        _private_dir(path.parent)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            os.fchmod(file.fileno(), 0o600)
            file.write(recording.text)


def _private_dir(path: Path) -> None:
    """Create a folder that only the owner can read."""
    path.mkdir(parents=True, exist_ok=True)
    path.chmod(stat.S_IRWXU)


class Sanitizer:
    """Replace secrets, private text and ids with fixed or fake values.

    Use one instance for all responses of a run,
    so that the same id gets the same fake value in each file.
    """

    def __init__(self, secrets: Secrets, run_prefix: str, own_values: set[str]) -> None:
        """Set up the sanitizer."""
        self._secrets = secrets
        self._run_prefix = run_prefix
        self._own_values = own_values
        self._ids: dict[tuple[type, str], Any] = {}
        self._id_counter = 0
        self._used_fakes: set[str] = set()
        self._private: dict[str, str] = {}
        self._private_counters: dict[str, int] = {}
        self._user: dict[str, str] = {}

    def collect(self, data: dict[str, Any]) -> None:
        """Find the private values of a response before any file is cleaned.

        Text that is private in one response can be in another response
        in a key that is not private, for example a list name in a filter.
        """
        for path, key, value in _walk(data):
            if key in SECRET_KEYS and isinstance(value, str) and value:
                self._secrets.add_seen(key, value)
            elif self._is_user_value(path, key):
                if value not in ("", None):
                    self._user[key] = str(value)
            elif (
                self._is_private(path, key)
                and key not in FIXED_BY_KEY
                and isinstance(value, str)
                and not self._is_own(value)
                and value not in NEUTRAL_VALUES | PUBLIC_NAMES
            ):
                self._private_value(key, value)

    def clean(self, data: dict[str, Any]) -> dict[str, Any]:
        """Return a cleaned copy of a response."""
        return self._clean_value((), "", data)

    def sensitive_values(self) -> dict[str, bool]:
        """Return the original values that a cleaned file must not hold.

        The value of each item is True if the check uses whole words only.
        """
        values = dict.fromkeys(self._private, True)
        values |= dict.fromkeys(self._user.values(), True)
        values |= dict.fromkeys(self._secrets.replacements(), False)
        return {value: whole_word for value, whole_word in values.items() if value}

    def _clean_value(self, path: tuple[str, ...], key: str, value: Any) -> Any:  # noqa: ANN401, PLR0911
        """Return the cleaned value of a key."""
        if isinstance(value, dict):
            child_path = (*path, key) if key else path
            return {
                child_key: self._clean_value(child_path, child_key, child)
                for child_key, child in value.items()
            }
        if isinstance(value, list):
            return [self._clean_value(path, key, item) for item in value]
        if key in SECRET_KEYS and isinstance(value, str) and value:
            return FIXED_SECRETS[key]
        if self._is_user_value(path, key):
            return FIXED_USER[key]
        if self._is_id(key):
            return self._fake_id(value)
        if self._is_private(path, key):
            return self._clean_private(key, value)
        if not isinstance(value, str):
            return value
        public = bool(path) and path[0] in PUBLIC_ROOTS
        return self._replace_text(value, public=public)

    def _clean_private(self, key: str, value: Any) -> Any:  # noqa: ANN401, PLR0911
        """Return the cleaned value of a key that holds text from the account."""
        if key in FIXED_BY_KEY:
            text, number = FIXED_BY_KEY[key]
            if isinstance(value, bool):
                return value
            if isinstance(value, (int, float)):
                return type(value)(number)
            return text if isinstance(value, str) and value else value
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return type(value)(0)
        if not isinstance(value, str):
            return value
        if self._is_own(value):
            return self._replace_text(value)
        if value in NEUTRAL_VALUES | PUBLIC_NAMES:
            return value
        return self._private_value(key, value)

    def _is_id(self, key: str) -> bool:
        """Return True if the key holds an id."""
        return key in ID_KEYS or key.endswith("_id")

    def _is_user_value(self, path: tuple[str, ...], key: str) -> bool:
        """Return True if the key is the id or the name of the account user."""
        return bool(path) and path[-1] == "user" and key in FIXED_USER

    def _is_private(self, path: tuple[str, ...], key: str) -> bool:
        """Return True if the key holds text from the account."""
        if path and path[0] in PUBLIC_ROOTS:
            return False
        if key != "$t":
            return key in PRIVATE_KEYS
        return not path or path[-1] not in PUBLIC_DOLLAR_T_PARENTS

    def _is_own(self, value: str) -> bool:
        """Return True if the run created the value."""
        return (
            self._run_prefix in value
            or value.startswith(OWN_TAG_PREFIX)
            or value in self._own_values
        )

    def _private_value(self, key: str, value: str) -> str:
        """Return the replacement of a private value."""
        if value not in self._private:
            label = key.strip("$").capitalize() or "Text"
            count = self._private_counters.get(label, 0) + 1
            self._private_counters[label] = count
            if key == "url":
                self._private[value] = f"https://example.com/url-{count}"
            else:
                self._private[value] = f"{label} {count}"
        return self._private[value]

    def _fake_id(self, value: Any) -> Any:  # noqa: ANN401
        """Return a fake id of the same type and length."""
        if isinstance(value, bool) or not isinstance(value, (str, int)):
            return value
        text = str(value)
        if text in NEUTRAL_VALUES:
            return value
        id_key = (type(value), text)
        if id_key not in self._ids:
            fake = text
            # A fake id must not be a kept value or a fake id of another id.
            while fake in NEUTRAL_VALUES or fake in self._used_fakes or fake == text:
                self._id_counter += 1
                if text.isdigit():
                    base = 10 ** (len(text) - 1) if len(text) > 1 else 0
                    fake = str(base + self._id_counter)
                else:
                    fake = f"{self._id_counter:0{len(text)}x}"[-len(text) :]
            self._used_fakes.add(fake)
            self._ids[id_key] = int(fake) if isinstance(value, int) else fake
        return self._ids[id_key]

    def _replace_text(self, value: str, *, public: bool = False) -> str:
        """Replace secrets and private text inside a text value.

        A public value, for example a time zone name in the time zone list,
        gets only the secrets replaced.
        """
        if (
            not public
            and value in self._private
            and not value.isdigit()
            and len(value) >= MIN_SUBSTRING_LENGTH
        ):
            return self._private[value]
        # Each replacement is kept apart until the end, so that a private word
        # (for example a tag named "test") does not change a replacement
        # (for example "test-token") or the run prefix.
        replaced: list[str] = []

        def keep(replacement: str) -> str:
            replaced.append(replacement)
            return f"\x00{len(replaced) - 1}\x00"

        value = value.replace(self._run_prefix, keep(RUN_PREFIX_BASE))
        secrets = self._secrets.replacements()
        for original in sorted(secrets, key=len, reverse=True):
            if original and original in value:
                value = value.replace(original, keep(secrets[original]))
        if not public:
            # The source of a task from another app holds the API key of that app.
            value = _API_SOURCE_PATTERN.sub(
                lambda _match: keep("api:other-api-key"),
                value,
            )
            # Private text is replaced as whole words only,
            # so that a list with the name "Work" does not change "Network".
            private = {
                original: replacement
                for original, replacement in self._private.items()
                if len(original) >= MIN_SUBSTRING_LENGTH and not original.isdigit()
            } | {
                original: FIXED_USER[key]
                for key, original in self._user.items()
                if key != "id" and len(original) >= MIN_SUBSTRING_LENGTH
            }
            for original in sorted(private, key=len, reverse=True):
                replacement = private[original]
                value = _word_pattern(original).sub(
                    lambda _match, replacement=replacement: keep(replacement),
                    value,
                )
        return re.sub(
            r"\x00(\d+)\x00",
            lambda match: replaced[int(match.group(1))],
            value,
        )


def _walk(
    value: Any,  # noqa: ANN401
    path: tuple[str, ...] = (),
    key: str = "",
) -> Iterator[tuple[tuple[str, ...], str, Any]]:
    """Yield the path, the key and the value of each leaf value."""
    if isinstance(value, dict):
        child_path = (*path, key) if key else path
        for child_key, child in value.items():
            yield from _walk(child, child_path, child_key)
    elif isinstance(value, list):
        for item in value:
            yield from _walk(item, path, key)
    else:
        yield path, key, value


_API_SOURCE_PATTERN = re.compile(r"^api:(?!test-api-key$)[0-9a-f]{16,}$")


# The values that the sanitizer writes. A private word in them is not a leak.
_PLACEHOLDER_PATTERN = re.compile(
    "|".join(
        re.escape(text)
        for text in sorted(
            {
                *FIXED_SECRETS.values(),
                *FIXED_USER.values(),
                RUN_PREFIX_BASE,
                "api:other-api-key",
            },
            key=len,
            reverse=True,
        )
    )
    + r"|https://example\.com/url-\d+",
)


def _word_pattern(value: str) -> re.Pattern[str]:
    """Return a pattern that finds the value as a whole word."""
    return re.compile(rf"(?<!\w){re.escape(value)}(?!\w)")


def find_leaks(text: str, sensitive_values: dict[str, bool]) -> list[str]:
    """Return a description of each sensitive value that the text holds.

    The text is a cleaned JSON file or the report.
    The description does not hold the value.
    """
    # Private text is not searched in public values, for example the method
    # names in rtm.reflection.getMethods, which can hold a tag name as a word.
    # A short or numeric value is only compared with values of keys that can
    # hold it, for example a tag named "ok" with "stat": "ok" is not a leak.
    public_strings: list[str] = []
    private_strings: list[str] = []
    try:
        strings = []
        for path, key, value in _walk(json.loads(text)):
            if not isinstance(value, (str, int)) or isinstance(value, bool):
                continue
            root = path[1:2] if path[:1] == ("rsp",) else path[:1]
            target = public_strings if set(root) & PUBLIC_ROOTS else strings
            target.append(str(value))
            if key in PRIVATE_KEYS or key in FIXED_USER or key in ID_KEYS:
                private_strings.append(str(value))
        is_json = True
    except ValueError:
        strings = [text]
        is_json = False
    strings = [_PLACEHOLDER_PATTERN.sub(" ", string) for string in strings]
    leaks = []
    for index, value in enumerate(sorted(sensitive_values)):
        exact = value.isdigit() or len(value) < MIN_SUBSTRING_LENGTH
        if exact and is_json:
            found = value in private_strings
        elif not value.isdigit() and len(value) < MIN_SUBSTRING_LENGTH:
            # The report: the cells with private values are cleaned.
            found = False
        elif exact or sensitive_values[value]:
            pattern = _word_pattern(value)
            found = any(pattern.search(string) for string in strings)
        else:
            found = any(value in string for string in strings + public_strings)
        if found:
            leaks.append(f"sensitive value #{index} ({len(value)} characters)")
    return leaks


def check_model(method: str, data: dict[str, Any] | None) -> str:
    """Parse a response with the aiortm model and return the result.

    The result holds the exception type and the field name, never a value.
    """
    if data is None:
        return "no JSON rsp object"
    model: type[DataClassJSONMixin] | None
    if data.get("stat") == "fail":
        model = BaseErrorResponse
    else:
        model = MODEL_FOR_METHOD.get(method)
    if model is None:
        return "no aiortm model"
    try:
        # The model hooks change the data, thus parse a copy.
        model.from_dict(copy.deepcopy(data))
    except Exception as err:  # noqa: BLE001
        details = [type(err).__name__]
        if field_name := getattr(err, "field_name", None):
            details.append(f"field {field_name}")
        if holder := getattr(err, "holder_class", None):
            details.append(f"in {getattr(holder, '__name__', holder)}")
        return f"{model.__name__}: FAIL ({', '.join(details)})"
    return f"{model.__name__}: pass"


def extract_method_names(data: dict[str, Any] | None) -> set[str]:
    """Return the method names in a rtm.reflection.getMethods response."""
    if data is None:
        return set()
    return {
        value
        for _, _, value in _walk(data)
        if isinstance(value, str) and re.fullmatch(r"rtm(\.\w+)+", value)
    }


@dataclass
class Options:
    """Represent the options of a run."""

    credentials_file: Path
    output_dir: Path
    groups: set[str] | None
    # None: run the sign-in flow only if the credentials file has no token.
    auth_flow: bool | None
    contact_username: str | None
    set_default_list: bool
    push_url: str | None
    keep_data: bool


@dataclass
class Context:
    """Represent the state of a run."""

    rec: Recorder
    options: Options
    run_prefix: str
    own_values: set[str] = field(default_factory=set)
    timeline: str | None = None
    list_id: str | None = None
    second_list_id: str | None = None
    location_id: str | None = None
    cleanup: list[tuple[str, Callable[[], Awaitable[Any]]]] = field(
        default_factory=list,
    )
    skipped: list[str] = field(default_factory=list)
    rtm_methods: set[str] = field(default_factory=set)
    group_errors: list[str] = field(default_factory=list)
    lists_with_other_tasks: set[str] = field(default_factory=set)
    cleanup_failed: list[str] = field(default_factory=list)
    error: str | None = None

    def own(self, value: str) -> str:
        """Remember a value that the run sends and return it."""
        self.own_values.add(value)
        return value

    def name(self, suffix: str) -> str:
        """Return a name with the run prefix."""
        return f"{self.run_prefix} {suffix}"

    async def write(
        self,
        group: str,
        name: str,
        method: str,
        /,
        **params: str | None,
    ) -> Recording:
        """Call a method that needs a timeline."""
        return await self.rec.call_params(
            group,
            name,
            method,
            {"timeline": self.timeline, **params},
        )

    def on_cleanup(self, label: str, action: Callable[[], Awaitable[Any]]) -> None:
        """Register an action that deletes created data at the end of the run."""
        self.cleanup.append((label, action))

    def forget(self, label: str) -> None:
        """Remove a cleanup action, after the run deleted the data itself."""
        self.cleanup = [item for item in self.cleanup if item[0] != label]


async def _ask(prompt: str) -> str:
    """Read a line in a daemon thread.

    The thread does not keep the script alive after Ctrl+C,
    as a thread of asyncio.to_thread does.
    """
    loop = asyncio.get_running_loop()
    future: asyncio.Future[str] = loop.create_future()

    def read() -> None:
        try:
            line = input(prompt)
        except EOFError:
            line = ""
        with contextlib.suppress(RuntimeError):
            loop.call_soon_threadsafe(_set_result, future, line)

    threading.Thread(target=read, daemon=True).start()
    return await future


def _set_result(future: asyncio.Future[str], value: str) -> None:
    """Set the result of a future that is not done."""
    if not future.done():
        future.set_result(value)


async def run_auth(ctx: Context) -> None:
    """Record the auth methods."""
    rec = ctx.rec
    group = "auth"
    auth_flow = ctx.options.auth_flow
    if auth_flow is None:
        auth_flow = not rec.secrets.token
    if auth_flow:
        frob_rec = await rec.call(group, "get_frob", "rtm.auth.getFrob", auth=False)
        if not frob_rec.ok or frob_rec.data is None:
            raise RecorderError("rtm.auth.getFrob failed")
        frob = str(frob_rec.data["frob"])
        rec.secrets.frobs.append(frob)
        params = {"api_key": rec.secrets.api_key, "perms": "delete", "frob": frob}
        params["api_sig"] = sign(rec.secrets.shared_secret, params)
        url = str(URL(AUTH_URL).with_query(params))
        print(f"\nAuthorize the app in the browser:\n{url}\n")
        await asyncio.to_thread(webbrowser.open, url)
        await _ask("Press Enter when the app is authorized. ")
        token_rec = await rec.call(
            group,
            "get_token",
            "rtm.auth.getToken",
            auth=False,
            frob=frob,
        )
        if not token_rec.ok or token_rec.data is None:
            raise RecorderError("rtm.auth.getToken failed")
        token = str(token_rec.data["auth"]["token"])
        if not rec.secrets.token:
            rec.secrets.token = token
            save_token(ctx.options.credentials_file, token)
            print(f"Saved the new token to {ctx.options.credentials_file}")
        else:
            # The new token is only used to check it. Keep it out of the files.
            rec.secrets.extra_tokens.append(token)
        await rec.call(
            group,
            "get_token_invalid_frob",
            "rtm.auth.getToken",
            auth=False,
            frob=frob,
            note="the frob was already used",
        )
    else:
        ctx.skipped.extend(["rtm.auth.getFrob", "rtm.auth.getToken"])
    if not rec.secrets.token:
        raise RecorderError("No token in the credentials file and no auth flow")
    await rec.call(group, "check_token", "rtm.auth.checkToken")
    await rec.call(
        group,
        "check_token_invalid",
        "rtm.auth.checkToken",
        auth=False,
        auth_token="invalid-token",  # noqa: S106
    )
    await rec.call(
        group,
        "test_login_bad_signature",
        "rtm.test.login",
        bad_signature=True,
    )


async def run_basic(ctx: Context) -> None:
    """Record the methods that do not change data."""
    rec = ctx.rec
    await rec.call("test", "echo", "rtm.test.echo", auth=False, aiortm="echo")
    await rec.call("test", "login", "rtm.test.login")
    await rec.call(
        "time",
        "convert",
        "rtm.time.convert",
        auth=False,
        to_timezone=ctx.own("Europe/Stockholm"),
        time="2027-01-15T12:00:00Z",
    )
    await rec.call(
        "time",
        "parse",
        "rtm.time.parse",
        auth=False,
        text="tomorrow at 3pm",
    )
    await rec.call(
        "time",
        "parse_invalid",
        "rtm.time.parse",
        auth=False,
        text="no date here",
    )
    await rec.call("timezones", "get_list", "rtm.timezones.getList", auth=False)
    await rec.call("settings", "get_list", "rtm.settings.getList")
    await rec.call("tags", "get_list", "rtm.tags.getList")
    locations = await rec.call("locations", "get_list", "rtm.locations.getList")
    if locations.ok and locations.data is not None:
        location_items = as_list(
            (locations.data.get("locations") or {}).get("location"),
        )
        if location_items:
            ctx.location_id = str(location_items[0]["id"])


async def run_reflection(ctx: Context) -> None:
    """Record the reflection methods and keep the method names of RTM."""
    rec = ctx.rec
    methods_rec = await rec.call(
        "reflection",
        "get_methods",
        "rtm.reflection.getMethods",
        auth=False,
    )
    methods = extract_method_names(methods_rec.data)
    ctx.rtm_methods = methods
    for method in sorted(methods):
        name = "get_method_info_" + method.removeprefix("rtm.").replace(".", "_")
        await rec.call(
            "reflection",
            name,
            "rtm.reflection.getMethodInfo",
            auth=False,
            method_name=method,
        )
    await rec.call(
        "reflection",
        "get_method_info_invalid",
        "rtm.reflection.getMethodInfo",
        auth=False,
        method_name="rtm.no.such.method",
    )


async def run_timelines(ctx: Context) -> None:
    """Record the timeline methods."""
    rec = ctx.rec
    timeline_rec = await rec.call("timelines", "create", "rtm.timelines.create")
    if not timeline_rec.ok or timeline_rec.data is None:
        raise RecorderError("rtm.timelines.create failed")
    ctx.timeline = str(timeline_rec.data["timeline"])
    invalid = await rec.call(
        "timelines",
        "invalid",
        "rtm.lists.add",
        timeline="1",
        name=ctx.own(ctx.name("invalid timeline")),
    )
    if invalid_id := created_id(ctx, invalid, "list"):
        _cleanup_list(ctx, invalid_id)


def created_id(ctx: Context, recording: Recording, key: str) -> str | None:
    """Return the id of the data that a create call made.

    Return None if RTM refused the call. If RTM accepted the call but the
    response has an unexpected shape, the data can't be deleted:
    add it to the report and return None.
    """
    if not recording.ok or recording.data is None:
        return None
    item = recording.data.get(key)
    if isinstance(item, dict) and item.get("id") not in (None, ""):
        return str(item["id"])
    ctx.cleanup_failed.append(
        f"{recording.group}/{recording.name}: unexpected response of "
        f"{recording.method}, the created data may not be deleted",
    )
    return None


def _cleanup_list(ctx: Context, list_id: str, *, smart: bool = False) -> None:
    """Delete a created list at the end of the run.

    Before the list is deleted, delete each task of the run that is left in it.
    Not for a Smart List: its tasks are in other lists of the user.
    """

    async def delete() -> None:
        if list_id in ctx.lists_with_other_tasks:
            # Deleting the list would change a task that the run did not create.
            ctx.cleanup_failed.append(
                f"list {list_id}: not deleted, it holds a task "
                "that the run did not create",
            )
            return
        await ctx.write(
            "cleanup",
            f"list_{list_id}",
            "rtm.lists.delete",
            list_id=list_id,
        )

    async def sweep() -> None:
        await _sweep_list(ctx, list_id)

    label = f"list {list_id}"
    ctx.on_cleanup(label, delete)
    if not smart:
        # Actions run in reverse order: the sweep runs before the delete.
        ctx.on_cleanup(label, sweep)


async def _sweep_list(ctx: Context, list_id: str) -> None:
    """Delete the tasks of the run that are left in a scratch list."""
    result = await ctx.rec.call(
        "cleanup",
        f"sweep_{list_id}",
        "rtm.tasks.getList",
        list_id=list_id,
    )
    if not result.ok or result.data is None:
        return
    for task_list in as_list((result.data.get("tasks") or {}).get("list")):
        if str(task_list.get("id")) != list_id:
            continue
        for series in as_list(task_list.get("taskseries")):
            for task in as_list(series.get("task")):
                if task.get("deleted"):
                    continue
                if ctx.run_prefix not in str(series.get("name", "")):
                    # Never delete a task that the run did not create.
                    ctx.lists_with_other_tasks.add(list_id)
                    ctx.cleanup_failed.append(
                        f"task {series.get('id')} in list {list_id}: "
                        "not created by the run, kept",
                    )
                    continue
                ref = TaskRef(list_id, str(series["id"]), str(task["id"]))
                await ctx.write(
                    "cleanup",
                    f"sweep_task_{ref.task_id}",
                    "rtm.tasks.delete",
                    **ref.params(),
                )


def _next_task(completed: Recording, recurring: TaskRef) -> TaskRef | None:
    """Return the task that RTM made when a recurring task was completed.

    Return None if the response of rtm.tasks.complete does not hold it.
    The sweep of the scratch list deletes it then.
    """
    if not completed.ok or completed.data is None:
        return None
    task_list = completed.data["list"]
    for series in as_list(task_list.get("taskseries")):
        for task in as_list(series.get("task")):
            if not task.get("completed") and str(task["id"]) != recurring.task_id:
                return TaskRef(str(task_list["id"]), str(series["id"]), str(task["id"]))
    return None


def _cleanup_next_task(ctx: Context, task: TaskRef) -> None:
    """Delete the next task of a recurring task series at the end of the run."""

    async def delete() -> None:
        await ctx.write(
            "cleanup",
            f"task_{task.task_id}",
            "rtm.tasks.delete",
            **task.params(),
        )

    ctx.on_cleanup(f"task {task.taskseries_id} next", delete)


def _cleanup_task(ctx: Context, task: TaskRef) -> None:
    """Delete a created task at the end of the run."""

    async def delete() -> None:
        await ctx.write(
            "cleanup",
            f"task_{task.task_id}",
            "rtm.tasks.delete",
            **task.params(),
        )

    ctx.on_cleanup(f"task {task.taskseries_id}", delete)


async def run_lists(ctx: Context) -> None:
    """Record the list methods."""
    group = "lists"
    await ctx.rec.call(group, "get_list", "rtm.lists.getList")
    added = await ctx.write(
        group,
        "add",
        "rtm.lists.add",
        name=ctx.own(ctx.name("list")),
    )
    list_id = created_id(ctx, added, "list")
    if list_id is None:
        raise RecorderError("rtm.lists.add failed")
    ctx.list_id = list_id
    _cleanup_list(ctx, ctx.list_id)

    second = await ctx.write(
        group,
        "add_second",
        "rtm.lists.add",
        name=ctx.own(ctx.name("list 2")),
    )
    if second_id := created_id(ctx, second, "list"):
        ctx.second_list_id = second_id
        _cleanup_list(ctx, ctx.second_list_id)
        await ctx.write(
            group,
            "set_name",
            "rtm.lists.setName",
            list_id=ctx.second_list_id,
            name=ctx.own(ctx.name("list 2 renamed")),
        )
        await ctx.write(
            group,
            "archive",
            "rtm.lists.archive",
            list_id=ctx.second_list_id,
        )
        await ctx.rec.call(group, "get_list_archived", "rtm.lists.getList")
        await ctx.write(
            group,
            "unarchive",
            "rtm.lists.unarchive",
            list_id=ctx.second_list_id,
        )

    smart = await ctx.write(
        group,
        "add_smart",
        "rtm.lists.add",
        name=ctx.own(ctx.name("smart list")),
        filter=ctx.own("priority:1"),
    )
    if smart_id := created_id(ctx, smart, "list"):
        _cleanup_list(ctx, smart_id, smart=True)
        await ctx.rec.call(group, "get_list_with_smart", "rtm.lists.getList")
        deleted = await ctx.write(group, "delete", "rtm.lists.delete", list_id=smart_id)
        if deleted.ok:
            ctx.forget(f"list {smart_id}")
    await ctx.write(
        group,
        "set_name_invalid_id",
        "rtm.lists.setName",
        list_id=INVALID_ID,
        name=ctx.own(ctx.name("invalid")),
    )
    await ctx.rec.call(group, "get_list_v2", "rtm.lists.getList", v="2")

    if ctx.options.set_default_list:
        await _record_default_list(ctx)
    else:
        ctx.skipped.append("rtm.lists.setDefaultList")


async def _record_default_list(ctx: Context) -> None:
    """Change the default list to the scratch list and back."""
    settings = await ctx.rec.call("lists", "settings_before", "rtm.settings.getList")
    if not settings.ok or settings.data is None:
        raise RecorderError("rtm.settings.getList failed")
    original = str(settings.data["settings"].get("defaultlist") or "")
    if not original:
        # RTM refuses an empty list_id, thus the setting can't be restored.
        ctx.skipped.append("rtm.lists.setDefaultList (the account has no default list)")
        return
    print(f"The default list id is {original}. It is restored at the end.")

    async def restore() -> None:
        await ctx.write(
            "cleanup",
            "restore_default_list",
            "rtm.lists.setDefaultList",
            list_id=original,
        )

    # Restore before the scratch list is deleted: actions run in reverse order.
    ctx.on_cleanup("default list", restore)
    await ctx.write(
        "lists",
        "set_default_list",
        "rtm.lists.setDefaultList",
        list_id=ctx.list_id,
    )
    await ctx.rec.call("settings", "get_list_scratch_default", "rtm.settings.getList")


async def _add_task(
    ctx: Context,
    name: str,
    recording_name: str,
    **params: str,
) -> TaskRef:
    """Add a task to the scratch list and return its ids."""
    added = await ctx.write(
        "tasks",
        recording_name,
        "rtm.tasks.add",
        list_id=ctx.list_id,
        name=ctx.own(name),
        **params,
    )
    if not added.ok or added.data is None:
        raise RecorderError("rtm.tasks.add failed")
    try:
        task = first_task(added.data)
    except (KeyError, IndexError, TypeError, AttributeError):
        # The sweep of the scratch list deletes the task.
        raise RecorderError("unexpected response of rtm.tasks.add") from None
    _cleanup_task(ctx, task)
    return task


async def _get_list(ctx: Context, name: str, **params: str | None) -> Recording:
    """Record the tasks of the scratch list."""
    return await ctx.rec.call_params(
        "tasks",
        name,
        "rtm.tasks.getList",
        {"list_id": ctx.list_id, **params},
    )


async def _server_time(ctx: Context, name: str) -> str:
    """Return the time of the RTM server, for last_sync."""
    now = await ctx.rec.call(
        "tasks_last_sync",
        name,
        "rtm.time.convert",
        auth=False,
        to_timezone=ctx.own("UTC"),
    )
    if not now.ok or now.data is None:
        raise RecorderError("rtm.time.convert failed")
    value = now.data["time"]
    text = str(value["$t"] if isinstance(value, dict) else value)
    return text if text.endswith("Z") else f"{text}Z"


async def run_tasks(ctx: Context) -> None:  # noqa: PLR0915
    """Record the task and note methods."""
    if ctx.list_id is None:
        # Without the scratch list, the tasks would go to the default list.
        raise RecorderError("No scratch list: the lists group failed")
    group = "tasks"
    await _get_list(ctx, "get_list_empty")
    task1 = await _add_task(ctx, ctx.name("task 1"), "add")
    await _get_list(ctx, "get_list_one_task")
    task2 = await _add_task(
        ctx,
        f"{ctx.name('task 2')} ^tomorrow !1 #{OWN_TAG_PREFIX}smart",
        "add_smart_add",
        parse="1",
    )
    await _get_list(ctx, "get_list_two_tasks")
    await _get_list(ctx, "get_list_filter", filter="priority:1")
    await _get_list(ctx, "get_list_v2", v="2")

    await ctx.write(
        group,
        "set_name",
        "rtm.tasks.setName",
        name=ctx.own(ctx.name("task 1 renamed")),
        **task1.params(),
    )
    for name, params in (
        ("set_due_date", {"due": "2027-01-15", "has_due_time": "0"}),
        ("set_due_date_time", {"due": "2027-01-15T14:00:00Z", "has_due_time": "1"}),
        ("set_due_date_parse", {"due": "next friday", "parse": "1"}),
        ("set_due_date_clear", {}),
    ):
        await ctx.write(group, name, "rtm.tasks.setDueDate", **params, **task1.params())
    for name, params in (
        ("set_start_date", {"start": "2027-01-10", "has_start_time": "0"}),
        ("set_start_date_clear", {}),
    ):
        await ctx.write(
            group,
            name,
            "rtm.tasks.setStartDate",
            v="2",
            **params,
            **task1.params(),
        )
    await ctx.write(
        group,
        "set_estimate",
        "rtm.tasks.setEstimate",
        estimate=ctx.own("2 hours"),
        **task1.params(),
    )
    await ctx.write(
        group,
        "set_estimate_clear",
        "rtm.tasks.setEstimate",
        estimate="",
        **task1.params(),
    )
    await ctx.write(
        group,
        "set_priority",
        "rtm.tasks.setPriority",
        priority="2",
        **task1.params(),
    )
    await ctx.write(
        group,
        "move_priority_up",
        "rtm.tasks.movePriority",
        direction="up",
        **task1.params(),
    )
    await ctx.write(
        group,
        "move_priority_down",
        "rtm.tasks.movePriority",
        direction="down",
        **task1.params(),
    )
    await ctx.write(
        group,
        "set_priority_clear",
        "rtm.tasks.setPriority",
        priority="N",
        **task1.params(),
    )
    url = ctx.own("https://example.com/aiortm")
    await ctx.write(group, "set_url", "rtm.tasks.setURL", url=url, **task1.params())
    await ctx.write(
        group,
        "set_url_clear",
        "rtm.tasks.setURL",
        url="",
        **task1.params(),
    )

    tag1, tag2, tag3 = (f"{OWN_TAG_PREFIX}{number}" for number in (1, 2, 3))
    await ctx.write(
        group,
        "set_tags_two",
        "rtm.tasks.setTags",
        tags=f"{tag1},{tag2}",
        **task1.params(),
    )
    await _get_list(ctx, "get_list_two_tags")
    await ctx.write(group, "add_tags", "rtm.tasks.addTags", tags=tag3, **task1.params())
    await ctx.write(
        group,
        "remove_tags",
        "rtm.tasks.removeTags",
        tags=f"{tag1},{tag2}",
        **task1.params(),
    )
    await _get_list(ctx, "get_list_one_tag")
    await ctx.rec.call("tags", "get_list_with_own_tags", "rtm.tags.getList")
    await ctx.write(
        group,
        "set_tags_clear",
        "rtm.tasks.setTags",
        tags="",
        **task1.params(),
    )

    if ctx.location_id:
        await ctx.write(
            group,
            "set_location",
            "rtm.tasks.setLocation",
            location_id=ctx.location_id,
            **task1.params(),
        )
        await _get_list(ctx, "get_list_location")
        await ctx.write(
            group,
            "set_location_clear",
            "rtm.tasks.setLocation",
            **task1.params(),
        )
    else:
        ctx.skipped.append("rtm.tasks.setLocation (the account has no location)")

    await ctx.write(group, "postpone", "rtm.tasks.postpone", **task1.params())
    await ctx.write(group, "postpone_again", "rtm.tasks.postpone", **task1.params())
    await _get_list(ctx, "get_list_postponed")

    recurring = await _add_task(ctx, ctx.name("task recurring"), "add_recurring")
    await ctx.write(
        group,
        "set_recurrence",
        "rtm.tasks.setRecurrence",
        repeat="every week",
        **recurring.params(),
    )
    completed = await ctx.write(
        group,
        "complete_recurring",
        "rtm.tasks.complete",
        **recurring.params(),
    )
    await _get_list(ctx, "get_list_recurring_completed")
    next_task = _next_task(completed, recurring)
    if next_task is not None:
        _cleanup_next_task(ctx, next_task)
        await ctx.write(
            group,
            "set_recurrence_clear",
            "rtm.tasks.setRecurrence",
            repeat="",
            **next_task.params(),
        )

    child = await _add_task(ctx, ctx.name("task child"), "add_child")
    await ctx.write(
        group,
        "set_parent_task",
        "rtm.tasks.setParentTask",
        v="2",
        parent_task_id=task1.task_id,
        **child.params(),
    )
    await _get_list(ctx, "get_list_subtask_v2", v="2")
    await _get_list(ctx, "get_list_subtask_v1")
    await ctx.write(
        group,
        "set_parent_task_clear",
        "rtm.tasks.setParentTask",
        v="2",
        **child.params(),
    )

    await _record_notes(ctx, task1)
    await _record_undo(ctx, task1)

    await ctx.write(group, "complete", "rtm.tasks.complete", **task1.params())
    await _get_list(ctx, "get_list_completed")
    await ctx.write(group, "uncomplete", "rtm.tasks.uncomplete", **task1.params())

    if ctx.second_list_id:
        moved = await ctx.write(
            group,
            "move_to",
            "rtm.tasks.moveTo",
            from_list_id=task1.list_id,
            to_list_id=ctx.second_list_id,
            taskseries_id=task1.taskseries_id,
            task_id=task1.task_id,
        )
        if moved.ok:
            ctx.forget(f"task {task1.taskseries_id}")
            task1 = TaskRef(ctx.second_list_id, task1.taskseries_id, task1.task_id)
            _cleanup_task(ctx, task1)

    deleted = await ctx.write(group, "delete", "rtm.tasks.delete", **child.params())
    if deleted.ok:
        ctx.forget(f"task {child.taskseries_id}")
    await ctx.write(
        group,
        "set_name_invalid_id",
        "rtm.tasks.setName",
        name=ctx.own(ctx.name("invalid")),
        list_id=ctx.list_id,
        taskseries_id=INVALID_ID,
        task_id=INVALID_ID,
    )

    await _record_last_sync(ctx, task2)


async def _record_notes(ctx: Context, task: TaskRef) -> None:
    """Record the note methods."""
    group = "tasks_notes"
    note1 = await ctx.write(
        group,
        "add",
        "rtm.tasks.notes.add",
        note_title=ctx.own(ctx.name("note 1")),
        note_text=ctx.own(ctx.name("note 1 text")),
        **task.params(),
    )
    await _get_list(ctx, "get_list_one_note")
    await ctx.write(
        group,
        "add_second",
        "rtm.tasks.notes.add",
        note_title=ctx.own(ctx.name("note 2")),
        note_text=ctx.own(ctx.name("note 2 text")),
        **task.params(),
    )
    await _get_list(ctx, "get_list_two_notes")
    if note1.ok and note1.data is not None:
        note_id = str(note1.data["note"]["id"])
        await ctx.write(
            group,
            "edit",
            "rtm.tasks.notes.edit",
            note_id=note_id,
            note_title=ctx.own(ctx.name("note 1 edited")),
            note_text=ctx.own(ctx.name("note 1 text edited")),
        )
        await ctx.write(group, "delete", "rtm.tasks.notes.delete", note_id=note_id)
    await ctx.write(
        group,
        "delete_invalid_id",
        "rtm.tasks.notes.delete",
        note_id=INVALID_ID,
    )


async def _record_undo(ctx: Context, task: TaskRef) -> None:
    """Record the undo of a transaction."""
    group = "transactions"
    renamed = await ctx.write(
        group,
        "set_name_to_undo",
        "rtm.tasks.setName",
        name=ctx.own(ctx.name("task 1 undo")),
        **task.params(),
    )
    if renamed.ok and renamed.data is not None:
        transaction_id = str(renamed.data["transaction"]["id"])
        await ctx.write(
            group,
            "undo",
            "rtm.transactions.undo",
            transaction_id=transaction_id,
        )
        await ctx.write(
            group,
            "undo_again",
            "rtm.transactions.undo",
            transaction_id=transaction_id,
        )
    await ctx.write(
        group,
        "undo_invalid_id",
        "rtm.transactions.undo",
        transaction_id=INVALID_ID,
    )


async def _record_last_sync(ctx: Context, changed: TaskRef) -> None:
    """Record tasks.getList with last_sync."""
    group = "tasks_last_sync"

    async def get_list(name: str, last_sync: str) -> None:
        await ctx.rec.call(
            group,
            name,
            "rtm.tasks.getList",
            list_id=ctx.list_id,
            last_sync=last_sync,
        )
        await ctx.rec.call(
            group,
            f"{name}_all_lists",
            "rtm.tasks.getList",
            last_sync=last_sync,
        )

    sync1 = await _server_time(ctx, "server_time_1")
    await get_list("get_list_nothing_changed", sync1)
    await ctx.write(
        group,
        "set_name",
        "rtm.tasks.setName",
        name=ctx.own(ctx.name("task 2 changed")),
        **changed.params(),
    )
    await get_list("get_list_one_changed", sync1)

    sync2 = await _server_time(ctx, "server_time_2")
    deleted = await ctx.write(
        group,
        "delete_one",
        "rtm.tasks.delete",
        **changed.params(),
    )
    if deleted.ok:
        ctx.forget(f"task {changed.taskseries_id}")
    await get_list("get_list_one_deleted", sync2)

    task_a = await _add_task(ctx, ctx.name("task deleted a"), "add_deleted_a")
    task_b = await _add_task(ctx, ctx.name("task deleted b"), "add_deleted_b")
    sync3 = await _server_time(ctx, "server_time_3")
    for label, task in (("a", task_a), ("b", task_b)):
        result = await ctx.write(
            group,
            f"delete_{label}",
            "rtm.tasks.delete",
            **task.params(),
        )
        if result.ok:
            ctx.forget(f"task {task.taskseries_id}")
    await get_list("get_list_two_deleted", sync3)


async def run_contacts_groups(ctx: Context) -> None:
    """Record the contact and group methods."""
    rec = ctx.rec
    await rec.call("contacts", "get_list", "rtm.contacts.getList")
    await ctx.write(
        "contacts",
        "add_contact_not_exist",
        "rtm.contacts.add",
        contact=ctx.own(f"{RUN_PREFIX_BASE}-no-such-user-{int(time.time())}"),
    )
    await ctx.write(
        "contacts",
        "delete_contact_id_invalid",
        "rtm.contacts.delete",
        contact_id=INVALID_ID,
    )

    await rec.call("groups", "get_list", "rtm.groups.getList")
    group_rec = await ctx.write(
        "groups",
        "add",
        "rtm.groups.add",
        group=ctx.own(ctx.name("group")),
    )
    group_id = created_id(ctx, group_rec, "group")
    if group_id:

        async def delete_group() -> None:
            await ctx.write(
                "cleanup",
                f"group_{group_id}",
                "rtm.groups.delete",
                group_id=group_id,
            )

        ctx.on_cleanup("group", delete_group)
        await rec.call("groups", "get_list_with_group", "rtm.groups.getList")

    username = ctx.options.contact_username
    if username and group_id:
        contact = await ctx.write(
            "contacts",
            "add",
            "rtm.contacts.add",
            contact=username,
        )
        if contact_id := created_id(ctx, contact, "contact"):

            async def delete_contact() -> None:
                await ctx.write(
                    "cleanup",
                    "contact",
                    "rtm.contacts.delete",
                    contact_id=contact_id,
                )

            ctx.on_cleanup("contact", delete_contact)
            await rec.call("contacts", "get_list_one_contact", "rtm.contacts.getList")
            await ctx.write(
                "groups",
                "add_contact",
                "rtm.groups.addContact",
                group_id=group_id,
                contact_id=contact_id,
            )
            await rec.call("groups", "get_list_with_contact", "rtm.groups.getList")
            await ctx.write(
                "groups",
                "remove_contact",
                "rtm.groups.removeContact",
                group_id=group_id,
                contact_id=contact_id,
            )
            deleted = await ctx.write(
                "contacts",
                "delete",
                "rtm.contacts.delete",
                contact_id=contact_id,
            )
            if deleted.ok:
                ctx.forget("contact")
    elif not username:
        ctx.skipped.extend(
            [
                "rtm.contacts.add (valid user)",
                "rtm.groups.addContact",
                "rtm.groups.removeContact",
            ],
        )
    if group_id:
        deleted = await ctx.write(
            "groups",
            "delete",
            "rtm.groups.delete",
            group_id=group_id,
        )
        if deleted.ok:
            ctx.forget("group")
    await ctx.write(
        "groups",
        "delete_invalid_id",
        "rtm.groups.delete",
        group_id=INVALID_ID,
    )


async def run_scripts(ctx: Context) -> None:
    """Record the MilkScript methods."""
    rec = ctx.rec
    group = "scripts"
    await rec.call(group, "get_list", "rtm.scripts.getList")
    added = await ctx.write(
        group,
        "add",
        "rtm.scripts.add",
        name=ctx.own(ctx.name("script")),
        code=ctx.own(f"'{RUN_PREFIX_BASE}';"),
    )
    script_id = created_id(ctx, added, "script")
    if script_id is None:
        return

    async def delete_script() -> None:
        await ctx.write("cleanup", "script", "rtm.scripts.delete", script_id=script_id)

    ctx.on_cleanup("script", delete_script)
    await rec.call(
        group,
        "get_list_by_name",
        "rtm.scripts.getList",
        name=ctx.name("script"),
    )
    await ctx.write(
        group,
        "set_name",
        "rtm.scripts.setName",
        script_id=script_id,
        name=ctx.own(ctx.name("script renamed")),
    )
    await ctx.write(
        group,
        "set_code",
        "rtm.scripts.setCode",
        script_id=script_id,
        code=ctx.own(f"'{RUN_PREFIX_BASE} 2';"),
    )
    await ctx.write(group, "run", "rtm.scripts.run", script_id=script_id)
    deleted = await ctx.write(
        group,
        "delete",
        "rtm.scripts.delete",
        script_id=script_id,
    )
    if deleted.ok:
        ctx.forget("script")
    await ctx.write(group, "run_invalid_id", "rtm.scripts.run", script_id=INVALID_ID)


async def run_push(ctx: Context) -> None:
    """Record the push methods."""
    rec = ctx.rec
    group = "push"
    await rec.call(group, "get_topics", "rtm.push.getTopics", auth=False)
    await rec.call(group, "get_subscriptions", "rtm.push.getSubscriptions")
    if not ctx.options.push_url:
        ctx.skipped.extend(["rtm.push.subscribe", "rtm.push.unsubscribe"])
        return
    subscribed = await ctx.write(
        group,
        "subscribe",
        "rtm.push.subscribe",
        url=ctx.options.push_url,
        topics="task_created",
        push_format="json",
        lease_seconds="300",
    )
    subscription_id = created_id(ctx, subscribed, "subscription")
    if subscription_id is None:
        return

    async def unsubscribe() -> None:
        await ctx.write(
            "cleanup",
            "subscription",
            "rtm.push.unsubscribe",
            subscription_id=subscription_id,
        )

    ctx.on_cleanup("subscription", unsubscribe)
    await rec.call(group, "get_subscriptions_one", "rtm.push.getSubscriptions")
    deleted = await ctx.write(
        group,
        "unsubscribe",
        "rtm.push.unsubscribe",
        subscription_id=subscription_id,
    )
    if deleted.ok:
        ctx.forget("subscription")


SCENARIOS: dict[str, Callable[[Context], Awaitable[Any]]] = {
    "basic": run_basic,
    "reflection": run_reflection,
    "lists": run_lists,
    "tasks": run_tasks,
    "contacts": run_contacts_groups,
    "scripts": run_scripts,
    "push": run_push,
}
# These groups need the scratch list.
# The tasks group needs the scratch lists and the location of the basic group.
NEEDS_GROUPS = {"tasks": ("basic", "lists")}


async def run_cleanup(ctx: Context) -> list[str]:
    """Delete the created data in reverse order and return what failed."""
    failed: list[str] = []
    first_recording = len(ctx.rec.recordings)
    if ctx.error and ctx.error.startswith(RequestBlockedError.__name__):
        await ctx.rec.sleep(CLEANUP_BLOCKED_DELAY)
    actions = list(reversed(ctx.cleanup))
    for index, (label, action) in enumerate(actions):
        try:
            await _run_cleanup_action(label, action, failed, ctx.rec.sleep)
        except asyncio.CancelledError:
            # A second Ctrl+C stops the cleanup. List what is left.
            failed.extend(
                f"{left}: not deleted, the cleanup was interrupted"
                for left, _ in actions[index:]
            )
            break
        except RequestBlockedError:
            # Do not send more requests. List what is left.
            failed.extend(
                f"{left}: not deleted, RTM blocks the requests"
                for left, _ in actions[index:]
            )
            break
    failed.extend(
        f"{recording.name}: RTM refused the call"
        for recording in ctx.rec.recordings[first_recording:]
        if not recording.ok
    )
    ctx.cleanup.clear()
    # The sweep adds the tasks that it keeps to ctx.cleanup_failed.
    return ctx.cleanup_failed + failed


async def _run_cleanup_action(
    label: str,
    action: Callable[[], Awaitable[Any]],
    failed: list[str],
    sleep: Callable[[float], Awaitable[None]],
) -> None:
    """Run a cleanup action, with retries.

    Raise RequestBlockedError if RTM still blocks the last attempt.
    """
    for attempt in range(CLEANUP_ATTEMPTS):
        try:
            await action()
            break
        except RequestBlockedError:
            if attempt == CLEANUP_ATTEMPTS - 1:
                raise
            await sleep(CLEANUP_BLOCKED_DELAY)
        except Exception as err:  # noqa: BLE001
            # Go on with the other actions: each one deletes other data.
            if attempt == CLEANUP_ATTEMPTS - 1:
                failed.append(f"{label}: {type(err).__name__}")
            else:
                await sleep(CLEANUP_RETRY_DELAY)


async def record(
    options: Options,
    secrets: Secrets,
    contexts: list[Context] | None = None,
) -> Context:
    """Run the scenarios, then delete the created data.

    The context is also added to contexts, so that the caller has it
    if a second Ctrl+C stops the cleanup.
    """
    run_prefix = f"{RUN_PREFIX_BASE}-{datetime.now(UTC):%Y%m%dT%H%M%S}"
    timeout = aiohttp.ClientTimeout(total=30)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        rec = Recorder(session, secrets, options.output_dir)
        ctx = Context(rec=rec, options=options, run_prefix=run_prefix)
        if contexts is not None:
            contexts.append(ctx)
        try:
            await run_scenarios(ctx)
        except asyncio.CancelledError:
            # Ctrl+C cancels the task. Delete the data and write the report.
            ctx.error = "interrupted"
            print("The run was interrupted")
        except Exception as err:  # noqa: BLE001
            # Do not put the text of other errors in the report:
            # it can hold a response value.
            detail = f": {err}" if isinstance(err, RecorderError) else ""
            ctx.error = f"{type(err).__name__}{detail}"
            print(f"The run stopped early: {ctx.error}")
        finally:
            ctx.cleanup_failed += [
                f"{method}: the call did not finish, look in the account "
                f"for data with the name prefix {run_prefix}"
                for method in rec.unfinished
            ]
            if options.keep_data:
                ctx.cleanup_failed += [
                    f"{label}: kept (--keep-data)" for label, _ in ctx.cleanup
                ]
            else:
                print("Deleting the created data")
                ctx.cleanup_failed = await run_cleanup(ctx)
    return ctx


async def run_scenarios(ctx: Context) -> None:
    """Run the scenario groups in order."""
    print("Recording auth")
    await run_auth(ctx)
    print("Recording timelines")
    await run_timelines(ctx)
    groups = set(ctx.options.groups or SCENARIOS)
    for group in list(groups):
        groups.update(NEEDS_GROUPS.get(group, ()))
    for group, scenario in SCENARIOS.items():
        if group not in groups:
            continue
        print(f"Recording {group}")
        try:
            await scenario(ctx)
        except (RecorderError, asyncio.CancelledError):
            raise
        except Exception as err:  # noqa: BLE001
            # A response shape that differs from the documentation is what the
            # script looks for: go on with the next group. The traceback is
            # only printed on the console, because it can hold a value.
            traceback.print_exc()
            ctx.group_errors.append(f"{group}: {type(err).__name__}")


def write_outputs(ctx: Context) -> list[str]:
    """Write the cleaned files and the report and return the leaking files."""
    output_dir = ctx.options.output_dir
    sanitizer = Sanitizer(ctx.rec.secrets, ctx.run_prefix, ctx.own_values)
    recordings = [item for item in ctx.rec.recordings if item.group != "cleanup"]
    for recording in recordings:
        if recording.data is not None:
            sanitizer.collect(recording.data)
    sensitive = sanitizer.sensitive_values()
    leaking = write_sanitized(output_dir, recordings, sanitizer, sensitive)
    rows = [report_row(recording, sanitizer) for recording in recordings]
    lines = report_lines(ctx, rows, leaking)
    report_leaks = 0
    for index, line in enumerate(lines):
        if find_leaks(_report_data(line), sensitive):
            report_leaks += 1
            lines[index] = "(line removed: it held a sensitive value)"
    if report_leaks:
        leaking.append(f"report.md: {report_leaks} lines removed")
    report = "\n".join(lines) + "\n"
    (output_dir / "report.md").write_text(report, encoding="utf-8")
    return leaking


def write_sanitized(
    output_dir: Path,
    recordings: list[Recording],
    sanitizer: Sanitizer,
    sensitive: dict[str, bool],
) -> list[str]:
    """Write a cleaned file for each response and return the leaking files.

    A file that fails the leak check is not written.
    """
    sanitized_dir = output_dir / "sanitized"
    if sanitized_dir.exists():
        shutil.rmtree(sanitized_dir)
    leaking = []
    for recording in recordings:
        if recording.data is None:
            continue
        path = sanitized_dir / recording.group / f"{recording.name}.json"
        cleaned = {"rsp": sanitizer.clean(recording.data)}
        text = json.dumps(cleaned, indent=2, ensure_ascii=False) + "\n"
        if leaks := find_leaks(text, sensitive):
            relative = path.relative_to(output_dir).as_posix()
            leaking.append(f"{relative}: {', '.join(leaks)}")
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return leaking


def report_row(recording: Recording, sanitizer: Sanitizer) -> str:
    """Return the report table row of a recording."""
    data = recording.data
    stat = str(data.get("stat")) if data else "-"
    if data and data.get("stat") == "fail":
        stat += f" {(data.get('err') or {}).get('code', '')}"
    params = ", ".join(
        f"{key}={sanitizer.clean({key: value})[key]}"
        for key, value in recording.params.items()
    )
    cells = (
        f"{recording.group}/{recording.name}",
        recording.method,
        params,
        str(recording.status),
        stat,
        check_model(recording.method, data),
        recording.note,
    )
    return "| " + " | ".join(cell.replace("|", "\\|") for cell in cells) + " |"


def _report_data(line: str) -> str:
    """Return the part of a report line that can hold data from the account.

    The other parts are text of the script and method names, which can hold
    a private word, for example a tag named "notes".
    """
    if line.startswith("| ") and not line.startswith(("| File", "| ---")):
        # Leave out the file name and the method name.
        return " | ".join(line.split(" | ")[2:])
    if line.startswith("- NOT DELETED"):
        return line
    return ""


def report_lines(ctx: Context, rows: list[str], leaking: list[str]) -> list[str]:
    """Return the lines of the report."""
    run_time = f"{datetime.now(UTC):%Y-%m-%d %H:%M} UTC"
    lines = [
        "# RTM API recording",
        "",
        f"- Run: {run_time}, {len(ctx.rec.recordings)} requests.",
    ]
    if ctx.error:
        lines.append(f"- The run stopped early: {ctx.error}")
    lines += [
        f"- A group stopped early (see the console): {item}"
        for item in ctx.group_errors
    ]
    lines += [
        "",
        "## Calls",
        "",
        "| File | Method | Parameters | HTTP | stat | Model check | Note |",
        "| --- | --- | --- | --- | --- | --- | --- |",
        *rows,
        "",
        "## Coverage",
        "",
    ]
    rtm_methods = ctx.rtm_methods
    all_methods = rtm_methods | DOCUMENTED_METHODS
    not_called = sorted(all_methods - ctx.rec.called_methods)
    lines.append(
        f"The documentation lists {len(DOCUMENTED_METHODS)} methods, "
        f"rtm.reflection.getMethods {len(rtm_methods)}. Not called in this run:",
    )
    lines += [f"- {method}" for method in not_called] or ["- none"]
    if not rtm_methods:
        lines += ["", "The reflection group did not run or gave no methods."]
    else:
        for title, methods in (
            (
                "Documented but not in rtm.reflection.getMethods:",
                DOCUMENTED_METHODS - rtm_methods,
            ),
            (
                "In rtm.reflection.getMethods but not documented:",
                rtm_methods - DOCUMENTED_METHODS,
            ),
        ):
            if methods:
                lines += ["", title, *(f"- {method}" for method in sorted(methods))]
    if ctx.skipped:
        lines += ["", "Skipped (option not set or not available):"]
        lines += [f"- {item}" for item in ctx.skipped]
    lines += ["", "## Cleanup", ""]
    lines += [f"- NOT DELETED: {item}" for item in ctx.cleanup_failed] or [
        "- All created data was deleted.",
    ]
    if leaking:
        lines += [
            "",
            "## Leak check",
            "",
            "These cleaned files hold a sensitive value and were not written:",
        ]
        lines += [f"- {item}" for item in leaking]
    return lines


def load_credentials(path: Path) -> dict[str, str]:
    """Load the credentials file that `aiortm authorize` writes."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise RecorderError(f"No credentials file {path}") from None
    except ValueError:
        raise RecorderError(f"Invalid credentials file {path}") from None
    if not isinstance(data, dict) or not data.get("api_key") or not data.get("secret"):
        raise RecorderError(f"The credentials file {path} needs api_key and secret")
    return data


def save_token(path: Path, token: str) -> None:
    """Add the token to the credentials file, with owner-only permissions."""
    data = json.loads(path.read_text(encoding="utf-8"))
    data["token"] = token
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as file:
        os.fchmod(file.fileno(), 0o600)
        file.write(json.dumps(data, indent=2))


def parse_args(argv: list[str] | None = None) -> Options:
    """Parse the command line."""
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--credentials-file",
        type=Path,
        default=Path("credentials.json"),
    )
    parser.add_argument("--output-dir", type=Path, default=Path("recordings"))
    parser.add_argument(
        "--group",
        action="append",
        choices=sorted(SCENARIOS),
        help="Run only this group. Repeat for more groups. Default: all groups.",
    )
    auth_flow = parser.add_mutually_exclusive_group()
    auth_flow.add_argument(
        "--auth-flow",
        action="store_true",
        help=(
            "Run the sign-in flow also if the credentials file has a token. "
            "Default: only if the file has no token."
        ),
    )
    auth_flow.add_argument(
        "--skip-auth-flow",
        action="store_true",
        help="Never run the sign-in flow (rtm.auth.getFrob and rtm.auth.getToken).",
    )
    parser.add_argument(
        "--contact-username",
        help="An RTM user name to add as a contact and to a group, then remove.",
    )
    parser.add_argument(
        "--set-default-list",
        action="store_true",
        help="Set the default list to the scratch list, then restore it.",
    )
    parser.add_argument("--push-url", help="A public HTTPS URL for rtm.push.subscribe.")
    parser.add_argument(
        "--keep-data",
        action="store_true",
        help="Do not delete the created data.",
    )
    args = parser.parse_args(argv)
    return Options(
        credentials_file=args.credentials_file,
        output_dir=args.output_dir,
        groups=set(args.group) if args.group else None,
        auth_flow=True if args.auth_flow else False if args.skip_auth_flow else None,
        contact_username=args.contact_username,
        set_default_list=args.set_default_list,
        push_url=args.push_url,
        keep_data=args.keep_data,
    )


def warn_if_not_ignored(path: Path) -> None:
    """Warn if git does not ignore the output folder."""
    git = shutil.which("git")
    if git is None:
        return
    result = subprocess.run(  # noqa: S603
        [git, "check-ignore", "-q", str(path)],
        check=False,
        capture_output=True,
    )
    # Return code 1: in a git repository and not ignored.
    if result.returncode == 1:
        print(
            f"Warning: git does not ignore {path}. Do not commit {path / 'raw'}.",
            file=sys.stderr,
        )


def main(argv: list[str] | None = None) -> int:
    """Run the recorder."""
    options = parse_args(argv)
    try:
        credentials = load_credentials(options.credentials_file)
    except RecorderError as err:
        print(f"Error: {err}", file=sys.stderr)
        return 1
    secrets = Secrets(
        api_key=credentials["api_key"],
        shared_secret=credentials["secret"],
        token=credentials.get("token") or None,
    )
    _private_dir(options.output_dir)
    warn_if_not_ignored(options.output_dir)
    contexts: list[Context] = []
    try:
        ctx = asyncio.run(record(options, secrets, contexts))
    except KeyboardInterrupt:
        if not contexts:
            return 1
        ctx = contexts[0]
        ctx.error = "interrupted"
        ctx.cleanup_failed += [
            f"{label}: not deleted, the cleanup was interrupted"
            for label, _ in ctx.cleanup
        ]
    leaking = write_outputs(ctx)
    print(f"Report: {options.output_dir / 'report.md'}")
    print(f"{options.output_dir / 'raw'} holds private data: do not share it.")
    for item in ctx.cleanup_failed:
        print(f"NOT DELETED: {item}", file=sys.stderr)
    if leaking:
        print("Leak check failed, see the report.", file=sys.stderr)
    failed = ctx.error or ctx.group_errors or leaking or ctx.cleanup_failed
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
