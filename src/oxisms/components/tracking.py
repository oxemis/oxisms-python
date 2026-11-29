"""Follow your messages: delivery status, replies of your recipients, statistics per sending."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from datetime import datetime
from typing import Any

from .._convert import split_list
from .._transport import QueryValue
from ..errors import invalid_argument
from ..objects import MessageStatus, Reply, StatisticsResult, StatusDefinition, StatusPage
from ._base import Component, format_date

STATUS_PAGE_MAX = 10000
"""Largest page of /status over a period (and default size)."""

PERIOD_MAX_DAYS = 31
"""Longest period accepted by /status and /replies, in days."""


def _non_empty(value: str | None) -> str | None:
    return None if value is None or value.strip() == "" else value.strip()


def _statuses(result: Any) -> tuple[MessageStatus, ...]:
    if not isinstance(result, list):
        return ()
    return tuple(MessageStatus.from_json(item) for item in result if isinstance(item, dict))


class TrackingAPI(Component):
    """Follow your messages: delivery status, replies of your recipients, statistics per sending.

    Reached with ``client.tracking_api``. API routes: https://api.oxisms.com/doc/#/tracking
    """

    STATUS_PAGE_MAX = STATUS_PAGE_MAX
    PERIOD_MAX_DAYS = PERIOD_MAX_DAYS

    def get_status_by_sending_id(self, sending_id: str) -> list[MessageStatus]:
        """Status of every message of a sending (``GET /status?sendingid=``). Empty if there is no information (yet).

        Args:
            sending_id: ID of the sending (``Sending.sending_id``).
        """
        return self.get_status(sending_id=sending_id)

    def get_status_by_token(self, token: str) -> MessageStatus | None:
        """Status of one message (``GET /status?token=``), None if the message is unknown.

        Args:
            token: ID of the message (``SendingRecipient.token`` in the answer of ``send()``).
        """
        statuses = self.get_status(token=token)
        return statuses[0] if statuses else None

    def get_status_by_recipient(self, recipient: str) -> list[MessageStatus]:
        """Status of the messages sent to a phone number (``GET /status?recipient=``).

        Args:
            recipient: Phone number, in international MSISDN format (e.g. ``"33601020304"``).
        """
        return self.get_status(recipient=recipient)

    def get_status(
        self, sending_id: str | None = None, token: str | None = None, recipient: str | None = None
    ) -> list[MessageStatus]:
        """Status of messages, by sending, message and/or recipient (``GET /status``). At least one criterion is
        required.

        Args:
            sending_id: ID of the sending.
            token: ID of a message.
            recipient: Phone number of the recipient (MSISDN format).

        Returns:
            The statuses; empty if there is no information.

        Raises:
            OxiSmsError: Code 666 (``INVALID_ARGUMENT``) if no criterion is given (no request is sent).
        """
        query = {"sendingid": _non_empty(sending_id), "token": _non_empty(token), "recipient": _non_empty(recipient)}
        if all(value is None for value in query.values()):
            raise invalid_argument("A sending ID, a token or a recipient is required.")
        return list(_statuses(self._transport.request("GET", "/status", query).json()))

    def get_status_page(
        self, start: datetime, end: datetime, after: int | None = None, limit: int | None = None
    ) -> StatusPage:
        """One page of the status of all the messages sent over a period (``GET /status?start=&end=``).

        Args:
            start: Start of the period (included).
            end: End of the period (excluded). The period can't exceed 31 days.
            after: ``next_after`` of the previous page (None for the first page).
            limit: Messages per page, 1 to 10000 (default 10000).

        Returns:
            The statuses, in the order of the sendings, and the value to get the next page.

        Raises:
            OxiSmsError: Code 400 for invalid dates or a period longer than 31 days.
        """
        query: dict[str, QueryValue] = {
            "start": format_date(start),
            "end": format_date(end),
            "after": after,
            "limit": limit,
        }
        response = self._transport.request("GET", "/status", query)
        header = (response.header("X-Next-After") or "").strip()
        next_after = int(header) if header.isascii() and header.isdigit() else None
        return StatusPage(_statuses(response.json()), next_after)

    def get_status_for_period(
        self, start: datetime, end: datetime, page_size: int | None = None
    ) -> Iterator[MessageStatus]:
        """Status of all the messages sent over a period, reading every page for you (``GET /status?start=&end=``).

        Pages are requested as you iterate::

            for status in client.tracking_api.get_status_for_period(start, end):
                ...

        Args:
            start: Start of the period (included).
            end: End of the period (excluded). The period can't exceed 31 days.
            page_size: Messages per request, 1 to 10000 (default 10000).
        """
        after: int | None = None
        while True:
            page = self.get_status_page(start, end, after, page_size)
            yield from page
            after = page.next_after
            if after is None:
                return

    def get_status_list(self) -> list[StatusDefinition]:
        """All the possible statuses of a message, with their descriptions (``GET /status/list``)."""
        result = self._transport.request("GET", "/status/list").json()
        if not isinstance(result, list):
            return []
        return [StatusDefinition.from_json(item) for item in result if isinstance(item, dict)]

    def get_replies_for_sending(self, sending_id: str) -> list[Reply]:
        """Replies to a sending (``GET /replies?sendingid=``). Only for messages sent with ``allow_reply``.

        Returns:
            The replies; empty if there is no reply (yet).
        """
        return self.get_replies(sending_id=sending_id)

    def get_replies_for_message(self, token: str) -> list[Reply]:
        """Replies to one message (``GET /replies?token=``).

        Args:
            token: ID of the message (``SendingRecipient.token``).
        """
        return self.get_replies(token=token)

    def get_replies_for_period(self, start: datetime, end: datetime) -> list[Reply]:
        """All the replies received over a period, on their reception date (``GET /replies?start=&end=``).

        Args:
            start: Start of the period (included).
            end: End of the period (excluded). The period can't exceed 31 days.

        Raises:
            OxiSmsError: Code 400 for invalid dates or a period longer than 31 days.
        """
        return self.get_replies(start=start, end=end)

    def get_replies(
        self,
        sending_id: str | None = None,
        token: str | None = None,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> list[Reply]:
        """Replies of your recipients (``GET /replies``), by sending, message and/or period. At least one
        criterion is required; ``start`` and ``end`` go together.

        Raises:
            OxiSmsError: Code 666 (``INVALID_ARGUMENT``) if no criterion is given, or only one of the dates (no
                request is sent).
        """
        if (start is None) != (end is None):
            raise invalid_argument("start and end are required together.")
        query = {
            "sendingid": _non_empty(sending_id),
            "token": _non_empty(token),
            "start": format_date(start),
            "end": format_date(end),
        }
        if all(value is None for value in query.values()):
            raise invalid_argument("A sending ID, a token, or a period (start and end) is required.")
        result = self._transport.request("GET", "/replies", query).json()
        if not isinstance(result, list):
            return []
        return [Reply.from_json(item) for item in result if isinstance(item, dict)]

    def get_statistics(self, sending_ids: str | Iterable[str]) -> StatisticsResult:
        """Delivery counters of one or more sendings (``GET /statistics?sendingid=``).

        Unknown sendings are not an error: see ``StatisticsResult.sending_ids_not_found``.

        Args:
            sending_ids: One ID, a list of IDs, or IDs separated by commas.

        Raises:
            OxiSmsError: Code 666 (``INVALID_ARGUMENT``) if no ID is given (no request is sent).
        """
        ids = split_list(sending_ids, ",")
        if not ids:
            raise invalid_argument("At least one sending ID is required.")
        return self._statistics({"sendingid": ",".join(ids)})

    def get_statistics_for_period(self, start: datetime | None = None, end: datetime | None = None) -> StatisticsResult:
        """Delivery counters of all the sendings made over a period (``GET /statistics?start=&end=``).

        With only one date, the other one is 30 days apart; the start can't be more than 365 days ago (the API
        moves it if needed: see ``StatisticsResult.start_date``).

        Returns:
            The statistics; empty if no sending was made over the period.

        Raises:
            OxiSmsError: Code 666 (``INVALID_ARGUMENT``) if neither date is given (no request is sent).
        """
        if start is None and end is None:
            raise invalid_argument("start and/or end is required.")
        return self._statistics({"start": format_date(start), "end": format_date(end)})

    def _statistics(self, query: Mapping[str, QueryValue]) -> StatisticsResult:
        return StatisticsResult.from_json(self._transport.request("GET", "/statistics", query).json())
