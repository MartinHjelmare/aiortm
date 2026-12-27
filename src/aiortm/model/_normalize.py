"""Provide helpers that normalise the RTM response data.

RTM sends an empty text for no value, the texts "0" and "1" for flags,
and sometimes a dict in place of a list with one item.
"""

from __future__ import annotations

from dataclasses import fields
from functools import cache
from types import NoneType
from typing import TYPE_CHECKING, Any, get_args, get_type_hints

if TYPE_CHECKING:
    from collections.abc import Iterable

    from _typeshed import DataclassInstance


def ensure_list(value: object) -> list[Any]:
    """Return the value as a list.

    A list stays as it is. None and an empty text give an empty list.
    Another value, for example a dict, gives a list with that one item.
    """
    if isinstance(value, list):
        return value
    if value is None or value == "":
        return []
    return [value]


def unwrap_list(value: object, key: str, *, strict: bool = False) -> list[Any]:
    """Return the items of the RTM form {key: items} as a list.

    A value that is not a dict is handled as the items.
    Set strict to raise KeyError for a dict without the key.
    """
    if isinstance(value, dict):
        return ensure_list(value[key] if strict else value.get(key))
    return ensure_list(value)


def deleted_dict_list(value: object, key: str) -> list[dict[str, Any]]:
    """Return the dicts in a part of the deleted element as a list.

    RTM can send one item as a dict in place of a list with one item.
    An empty value gives an empty list. Raise ValueError for another value,
    also for an item in a list that is not a dict with keys, because the JSON
    form of the deleted element is not documented.
    Do not put the value in the error text.
    """
    if value in ("", None, [], {}):
        return []
    if isinstance(value, dict):
        return [value]
    if isinstance(value, list) and all(
        isinstance(item, dict) and item for item in value
    ):
        return value
    msg = f"Unexpected value for {key} in the deleted element"
    raise ValueError(msg)


def deleted_required(item: dict[str, Any], key: str) -> object:
    """Return the value of a key that a part of the deleted element must have."""
    if key not in item:
        msg = f"Missing {key} in the deleted element"
        raise ValueError(msg)
    return item[key]


def normalize_list(
    d: dict[Any, Any],
    key: str,
    item_key: str | None = None,
    *,
    strict: bool = False,
) -> None:
    """Make the value of the key a list, if the key is there.

    Set item_key if RTM wraps the items in a dict: {item_key: items}.
    Set strict to raise KeyError for a wrapper dict without the item key.
    """
    if key not in d:
        return
    if item_key is None:
        d[key] = ensure_list(d[key])
    else:
        d[key] = unwrap_list(d[key], item_key, strict=strict)


def flags_to_bool(d: dict[Any, Any], keys: Iterable[str]) -> None:
    """Convert the RTM flag texts "0" and "1" of the keys to booleans."""
    for key in keys:
        if isinstance(value := d.get(key), str):
            d[key] = value == "1"


def empty_to_none(d: dict[Any, Any], keys: Iterable[str]) -> None:
    """Set None for each of the keys that has an empty text."""
    for key in keys:
        if d.get(key) == "":
            d[key] = None


@cache
def nullable_keys(cls: type[DataclassInstance]) -> frozenset[str]:
    """Return the response keys of the dataclass fields that can be None.

    The response key is the alias of the field, or else the field name.
    """
    hints = get_type_hints(cls)
    return frozenset(
        item.metadata.get("alias") or item.name
        for item in fields(cls)
        if NoneType in get_args(hints[item.name])
    )
