"""The sendings made on your account."""

from __future__ import annotations

from datetime import datetime

from .._transport import QueryValue
from ..errors import invalid_argument
from ..objects import HistoryEntry, HistoryResult
from ._base import Component, format_date

TYPE_ALL = "all"
"""History filter on the type: every sending (default)."""
TYPE_CAMPAIGN = "campaign"
"""History filter on the type: campaigns, sent from the OxiSMS software or from the OxiSMS web application."""
TYPE_API = "api"
"""History filter on the type: what your own program sent through the API."""

SOURCE_SOFTWARE = "software"
"""History filter on the tool: the OxiSMS software installed on a computer."""
SOURCE_APP = "app"
"""History filter on the tool: the OxiSMS web application (sms.oxemis.com)."""
SOURCE_API = "api"
"""History filter on the tool: your own program calling the API."""

_TYPES = (TYPE_ALL, TYPE_CAMPAIGN, TYPE_API)
_SOURCES = (SOURCE_SOFTWARE, SOURCE_APP, SOURCE_API)


class HistoryAPI(Component):
    """The sendings made on your account (campaigns and API sendings).

    Reached with ``client.history_api``. API route: https://api.oxisms.com/doc/#/history
    """

    TYPE_ALL = TYPE_ALL
    TYPE_CAMPAIGN = TYPE_CAMPAIGN
    TYPE_API = TYPE_API
    SOURCE_SOFTWARE = SOURCE_SOFTWARE
    SOURCE_APP = SOURCE_APP
    SOURCE_API = SOURCE_API

    def get_history(
        self,
        start: datetime | None = None,
        end: datetime | None = None,
        type: str | None = None,
        source: str | None = None,
    ) -> HistoryResult:
        """Sendings made over a period (``GET /history``).

        Dates: with no date, the last 7 days; with only one date, the other one is 7 days apart (never after
        now). The start can't be more than 700 days ago (the API moves it if needed): the period actually used is
        given by ``HistoryResult.start_date`` and ``end_date``.

        Args:
            start: Minimum sending date.
            end: Maximum sending date.
            type: ``TYPE_ALL`` (default), ``TYPE_CAMPAIGN`` or ``TYPE_API``.
            source: ``SOURCE_SOFTWARE``, ``SOURCE_APP`` or ``SOURCE_API`` (default: all).

        Returns:
            The sendings; empty if no sending was made over the period.

        Raises:
            OxiSmsError: Code 666 (``INVALID_ARGUMENT``) if ``type`` or ``source`` is not one of the constants
                (no request is sent).
        """
        return self._history(_query(start, end, type, source))

    def get_sending(
        self, sending_id: str, start: datetime | None = None, end: datetime | None = None
    ) -> HistoryEntry | None:
        """One sending, searched in the sendings of a period (``GET /history?sendingid=``).

        The search is limited to the period (by default the last 7 days, see ``get_history()``): give the dates
        when the sending is older.

        Returns:
            The sending, or None if it is not found in the period.
        """
        query = _query(start, end, None, None)
        query["sendingid"] = sending_id
        entries = self._history(query).entries
        return entries[0] if entries else None

    def _history(self, query: dict[str, QueryValue]) -> HistoryResult:
        return HistoryResult.from_json(self._transport.request("GET", "/history", query).json())


def _query(start: datetime | None, end: datetime | None, type: str | None, source: str | None) -> dict[str, QueryValue]:
    if type is not None and type.lower() not in _TYPES:
        raise invalid_argument(f"Invalid type {type!r} (expected 'all', 'campaign' or 'api').")
    if source is not None and source.lower() not in _SOURCES:
        raise invalid_argument(f"Invalid source {source!r} (expected 'software', 'app' or 'api').")
    return {
        "start": format_date(start),
        "end": format_date(end),
        "type": None if type is None else type.lower(),
        "source": None if source is None else source.lower(),
    }
