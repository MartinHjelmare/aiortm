"""Test the helpers that normalise the RTM response data."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from mashumaro import field_options
import pytest

from aiortm.model._normalize import (
    empty_to_none,
    ensure_list,
    flags_to_bool,
    normalize_list,
    nullable_keys,
    unwrap_list,
)
from aiortm.model.tasks import NoteResponse, TaskSeriesResponse


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ([1, 2], [1, 2]),
        ([], []),
        (None, []),
        ("", []),
        ({"id": "1"}, [{"id": "1"}]),
        ("home", ["home"]),
    ],
)
def test_ensure_list(value: object, expected: list[Any]) -> None:
    """Test that a value becomes a list."""
    assert ensure_list(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ({"tag": ["home", "work"]}, ["home", "work"]),
        ({"tag": "home"}, ["home"]),
        ({}, []),
        ({"tag": ""}, []),
        (["home"], ["home"]),
        ([], []),
        ("", []),
    ],
)
def test_unwrap_list(value: object, expected: list[Any]) -> None:
    """Test that the items of the RTM form {key: items} become a list."""
    assert unwrap_list(value, "tag") == expected


def test_unwrap_list_strict() -> None:
    """Test that strict raises KeyError for a dict without the key."""
    assert unwrap_list({"tag": "home"}, "tag", strict=True) == ["home"]
    with pytest.raises(KeyError):
        unwrap_list({}, "tag", strict=True)


@pytest.mark.parametrize(
    ("data", "key", "item_key", "expected"),
    [
        ({"tags": {"tag": "home"}}, "tags", "tag", {"tags": ["home"]}),
        ({"task": {"id": "1"}}, "task", None, {"task": [{"id": "1"}]}),
        ({}, "tags", "tag", {}),
        ({}, "task", None, {}),
    ],
)
def test_normalize_list(
    data: dict[str, Any],
    key: str,
    item_key: str | None,
    expected: dict[str, Any],
) -> None:
    """Test that the value of a key becomes a list when the key is there."""
    normalize_list(data, key, item_key)

    assert data == expected


def test_flags_to_bool() -> None:
    """Test that the RTM flag texts become booleans."""
    data: dict[str, Any] = {"a": "1", "b": "0", "c": True, "d": "x"}
    flags_to_bool(data, ("a", "b", "c", "e"))

    assert data == {"a": True, "b": False, "c": True, "d": "x"}


def test_empty_to_none() -> None:
    """Test that an empty text becomes None only for the given keys."""
    data: dict[str, Any] = {"a": "", "b": "", "c": "x"}
    empty_to_none(data, ("a", "c", "d"))

    assert data == {"a": None, "b": "", "c": "x"}


def test_nullable_keys() -> None:
    """Test the response keys of the fields that can be None."""
    assert nullable_keys(NoteResponse) == {"title", "$t"}
    assert nullable_keys(TaskSeriesResponse) == {"location_id", "url"}


@dataclass
class _NoAliasModel:
    """Represent a model with field options and no alias."""

    value: str | None = field(metadata=field_options(), default=None)


def test_nullable_keys_field_options_without_alias() -> None:
    """Test that a field with field options and no alias uses the field name."""
    assert nullable_keys(_NoAliasModel) == {"value"}
