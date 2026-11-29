"""Base of the *API components (internal)."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime

from .._convert import split_list
from .._transport import Transport
from ..message import format_datetime


class Component:
    """Base class of the *API components. All the components of a client share its HTTP client."""

    def __init__(self, transport: Transport) -> None:
        self._transport = transport


def format_date(moment: datetime | None) -> str | None:
    """Date as sent to the API (RFC 3339, e.g. ``"2026-11-01T00:00:00+01:00"``), or None."""
    return None if moment is None else format_datetime(moment)


def phone_number_list(phone_numbers: str | Iterable[str]) -> list[str]:
    """Phone numbers given as a list or as a string separated by ``;``, trimmed, empty ones removed."""
    return split_list(phone_numbers, ";")
