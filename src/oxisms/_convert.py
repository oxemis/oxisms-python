"""Reading of the JSON values sent by the API (internal).

Rules shared by every object of the library:

- field names are compared without case (``"CompanyName"``, ``"companyname"``...);
- unknown fields are ignored (the API may add new ones);
- any value is accepted (``null``, a number sent as a string, ``"12,5"``...): a missing or unreadable
  field gives the default value, never an exception.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Iterable, Mapping
from datetime import date, datetime, timedelta, timezone
from typing import Any

from ._timezone import PARIS

_INTEGER = re.compile(r"^[+-]?\d+$")
_NUMBER = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")
_DATETIME = re.compile(
    r"^(\d{4})-(\d{2})-(\d{2})"
    r"(?:[Tt ](\d{2}):(\d{2})(?::(\d{2})(?:[.,](\d+))?)?)?"
    r"\s*([Zz]|[+-]\d{2}(?::?\d{2})?)?$"
)
_DAY = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")


def to_opt_str(value: object) -> str | None:
    """A scalar as a string (``33`` gives ``"33"``), or None."""
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else repr(value)
    return None


def to_str(value: object, default: str = "") -> str:
    result = to_opt_str(value)
    return default if result is None else result


def to_opt_float(value: object) -> float | None:
    """A number, also read from a string (``"4.5"``, ``"12,5"``), or None."""
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, (int, float)):
        number = float(value)
    elif isinstance(value, str):
        text = value.strip().replace(",", ".")
        if not _NUMBER.match(text):
            return None
        number = float(text)
    else:
        return None
    return number if math.isfinite(number) else None


def to_float(value: object, default: float = 0.0) -> float:
    result = to_opt_float(value)
    return default if result is None else result


def to_opt_int(value: object) -> int | None:
    """An integer (decimals are dropped), or None."""
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    if isinstance(value, str) and _INTEGER.match(value.strip()):
        return int(value.strip())
    number = to_opt_float(value)
    return None if number is None else int(number)


def to_int(value: object, default: int = 0) -> int:
    result = to_opt_int(value)
    return default if result is None else result


def to_opt_bool(value: object) -> bool | None:
    """A boolean, also read from a number or a string (``"1"``, ``"true"``, ``"no"``...), or None."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ("1", "true", "yes", "on"):
            return True
        if text in ("0", "false", "no", "off", ""):
            return False
    return None


def to_bool(value: object, default: bool = False) -> bool:
    result = to_opt_bool(value)
    return default if result is None else result


def to_datetime(value: object) -> datetime | None:
    """An instant sent by the API (RFC 3339, with its offset), or None if empty or unreadable.

    The result always has a time zone: a value without offset is read in Paris time, the time zone of the API.
    """
    if not isinstance(value, str):
        return None
    text = value.strip()
    if text == "" or text.startswith("0000-00-00"):
        return None
    match = _DATETIME.match(text)
    if match is None:
        return None
    year, month, day, hour, minute, second, fraction, offset = match.groups()
    microsecond = int((fraction or "0")[:6].ljust(6, "0"))
    try:
        moment = datetime(
            int(year), int(month), int(day), int(hour or 0), int(minute or 0), int(second or 0), microsecond
        )
        if offset is None:
            return moment.replace(tzinfo=PARIS)
        if offset in ("Z", "z"):
            return moment.replace(tzinfo=timezone.utc)
        digits = offset[1:].replace(":", "")
        delta = timedelta(hours=int(digits[:2]), minutes=int(digits[2:4] or 0))
        return moment.replace(tzinfo=timezone(delta if offset[0] == "+" else -delta))
    except ValueError:
        return None


def to_day(value: object) -> date | None:
    """A calendar day sent by the API (``"YYYY-MM-DD"``), or None.

    A full instant (``"2026-12-31T23:30:00Z"``) gives its day in Paris time.
    """
    if not isinstance(value, str):
        return None
    text = value.strip()
    if text == "" or text.startswith("0000-00-00"):
        return None
    if len(text) > 10:
        moment = to_datetime(text)
        if moment is not None:
            return moment.astimezone(PARIS).date()
    match = _DAY.match(text)
    if match is None:
        return None
    try:
        return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    except ValueError:
        return None


def to_str_list(value: object) -> tuple[str, ...]:
    """A list of strings (items that are not scalars are ignored)."""
    if not isinstance(value, list):
        return ()
    items = (to_opt_str(item) for item in value)
    return tuple(item for item in items if item is not None)


def to_list(value: object) -> list[Any]:
    """A JSON list kept as received, anything else gives an empty list."""
    return list(value) if isinstance(value, list) else []


def to_dict(value: object) -> dict[str, Any] | None:
    """A JSON object (a copy), or None."""
    if not isinstance(value, Mapping):
        return None
    return {str(key): item for key, item in value.items()}


def to_text(value: object) -> str:
    """A scalar as a string, a list or an object as compact JSON."""
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return to_str(value)


class Fields:
    """The fields of a JSON object, read without case. Anything that is not an object has no field."""

    __slots__ = ("_values",)

    def __init__(self, data: object) -> None:
        self._values: dict[str, Any] = {}
        if isinstance(data, Mapping):
            for key, value in data.items():
                if isinstance(key, str):
                    self._values[key.lower()] = value

    def get(self, *names: str) -> Any:
        """Value of the first of these fields that is present and not null, or None."""
        for name in names:
            value = self._values.get(name.lower())
            if value is not None:
                return value
        return None

    def text(self, *names: str, default: str = "") -> str:
        return to_str(self.get(*names), default)

    def opt_text(self, *names: str) -> str | None:
        return to_opt_str(self.get(*names))

    def number(self, *names: str) -> float:
        return to_float(self.get(*names))

    def opt_number(self, *names: str) -> float | None:
        return to_opt_float(self.get(*names))

    def integer(self, *names: str) -> int:
        return to_int(self.get(*names))

    def opt_integer(self, *names: str) -> int | None:
        return to_opt_int(self.get(*names))

    def flag(self, *names: str) -> bool:
        return to_bool(self.get(*names))

    def opt_flag(self, *names: str) -> bool | None:
        return to_opt_bool(self.get(*names))

    def instant(self, *names: str) -> datetime | None:
        return to_datetime(self.get(*names))

    def day(self, *names: str) -> date | None:
        return to_day(self.get(*names))

    def strings(self, *names: str) -> tuple[str, ...]:
        return to_str_list(self.get(*names))

    def items(self, *names: str) -> list[Any]:
        return to_list(self.get(*names))

    def mapping(self, *names: str) -> dict[str, Any] | None:
        return to_dict(self.get(*names))


def split_list(values: str | Iterable[object], separator: str) -> list[str]:
    """Items given as a list or as a string separated by ``separator``, trimmed, empty ones removed."""
    items: Iterable[object] = values.split(separator) if isinstance(values, str) else values
    result: list[str] = []
    for item in items:
        text = to_opt_str(item)
        if text is not None and text.strip() != "":
            result.append(text.strip())
    return result
