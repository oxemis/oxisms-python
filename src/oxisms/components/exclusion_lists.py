"""Your unsubscribe list (/blacklist) and your bounce list (/bouncelist)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from ..errors import invalid_argument
from ..objects import ExclusionEntry, ExclusionList, ListUpdateResult
from ._base import Component, phone_number_list


class _ExclusionListAPI(Component):
    """Common code of the unsubscribe list and of the bounce list: both routes have the same parameters and answers."""

    _route = ""

    def _phone_numbers(self, last_id: int) -> dict[int, str]:
        entries = _parse_entries(self._transport.request("GET", self._route, {"lastid": last_id}).json())
        return {entry.id: entry.phone_number for entry in entries}

    def _entries(self, last_id: int, with_details: bool) -> ExclusionList:
        response = self._transport.request(
            "GET", self._route, {"lastid": last_id, "details": "1" if with_details else None}
        )
        entries = _parse_entries(response.json())
        complete: bool | None = None
        if with_details:
            header = response.header("x-oxisms-details")
            # No header on an empty list ("204 No Content"): nothing is missing
            complete = len(entries) == 0 if header is None else header.strip() == "1"
        return ExclusionList(entries, complete)

    def _update(self, method: str, phone_numbers: str | Iterable[str]) -> ListUpdateResult:
        """Add or remove phone numbers. The numbers are sent in the JSON body, never in the URL: they are
        personal data, and URLs end up in server logs."""
        numbers = phone_number_list(phone_numbers)
        if not numbers:
            raise invalid_argument("The list of phone numbers is empty.")
        response = self._transport.request(method, self._route, json_body={"PhoneNumbers": numbers})
        return ListUpdateResult.from_json(response.json())


def _parse_entries(result: Any) -> tuple[ExclusionEntry, ...]:
    # The API sends a bare list; a {"query": ..., "data": [...]} envelope is also read, in case it is ever used
    if isinstance(result, dict) and "data" in result:
        result = result["data"]
    if not isinstance(result, list):
        return ()
    return tuple(ExclusionEntry.from_json(item) for item in result if isinstance(item, dict))


class BlacklistsAPI(_ExclusionListAPI):
    """Your unsubscribe list: the recipients who asked to receive no more SMS from you (answer "STOP",
    unsubscribe link), plus the numbers you added yourself. These numbers are automatically removed from your
    sendings (see ``SendingRecipient.FILTERED_UNSUBSCRIBED``).

    Reached with ``client.blacklists_api`` (historical name of the route). API routes:
    https://api.oxisms.com/doc/#/blacklist
    """

    _route = "/blacklist"

    def get_blacklisted_phone_numbers(self, last_id: int = -1) -> dict[int, str]:
        """Phone numbers of your unsubscribe list, indexed by their ID (``GET /blacklist``).

        Args:
            last_id: Get only the numbers added after this ID (-1: the whole list).

        Returns:
            ``{id: phone number}`` (international MSISDN format); empty if the list is empty.
        """
        return self._phone_numbers(last_id)

    def get_blacklist_entries(self, last_id: int = -1, with_details: bool = True) -> ExclusionList:
        """Entries of your unsubscribe list, with the date each number was added and its origin
        (``GET /blacklist?details=1``).

        Args:
            last_id: Get only the entries added after this ID (-1: the whole list).
            with_details: False to skip the date and origin (faster on a long list).

        Returns:
            The entries (origin ``ExclusionEntry.SOURCE_SMS`` or ``SOURCE_MANUAL``); empty if the list is empty.
        """
        return self._entries(last_id, with_details)

    def add_to_blacklist(self, phone_numbers: str | Iterable[str]) -> ListUpdateResult:
        """Add phone numbers to your unsubscribe list (``POST /blacklist``).

        A refused number is not an exception: check ``ListUpdateResult.is_success`` or ``errors``.

        Args:
            phone_numbers: One number, a list of numbers, or numbers separated by ``;``.

        Returns:
            Numbers added (``ok``) and refused (``errors``).

        Raises:
            OxiSmsError: Code 666 (``INVALID_ARGUMENT``) if the list is empty (no request is sent), 400 if no
                number is valid, or any other error of the API.
        """
        return self._update("POST", phone_numbers)

    def remove_from_blacklist(self, phone_numbers: str | Iterable[str]) -> ListUpdateResult:
        """Remove phone numbers from your unsubscribe list (``DELETE /blacklist``).

        Args:
            phone_numbers: One number, a list of numbers, or numbers separated by ``;``.

        Returns:
            Numbers removed (``ok``) and refused (``errors``).

        Raises:
            OxiSmsError: Code 666 (``INVALID_ARGUMENT``) if the list is empty (no request is sent), or any error
                of the API.
        """
        return self._update("DELETE", phone_numbers)


class BouncesAPI(_ExclusionListAPI):
    """Your bounce list: the invalid phone numbers, detected after failed deliveries or added by you. These
    numbers are automatically removed from your sendings (see ``SendingRecipient.FILTERED_BOUNCED``).

    Reached with ``client.bounces_api``. API routes: https://api.oxisms.com/doc/#/bouncelist
    """

    _route = "/bouncelist"

    def get_bounced_phone_numbers(self, last_id: int = -1) -> dict[int, str]:
        """Phone numbers of your bounce list, indexed by their ID (``GET /bouncelist``).

        Args:
            last_id: Get only the numbers added after this ID (-1: the whole list).

        Returns:
            ``{id: phone number}`` (international MSISDN format); empty if the list is empty.
        """
        return self._phone_numbers(last_id)

    def get_bouncelist_entries(self, last_id: int = -1, with_details: bool = True) -> ExclusionList:
        """Entries of your bounce list, with the date each number was added and its origin
        (``GET /bouncelist?details=1``).

        Args:
            last_id: Get only the entries added after this ID (-1: the whole list).
            with_details: False to skip the date and origin (faster on a long list).

        Returns:
            The entries (origin ``ExclusionEntry.SOURCE_DETECTED`` or ``SOURCE_MANUAL``); empty if the list is
            empty.
        """
        return self._entries(last_id, with_details)

    def add_to_bouncelist(self, phone_numbers: str | Iterable[str]) -> ListUpdateResult:
        """Add phone numbers to your bounce list (``POST /bouncelist``).

        A refused number is not an exception: check ``ListUpdateResult.is_success`` or ``errors``.

        Args:
            phone_numbers: One number, a list of numbers, or numbers separated by ``;``.

        Returns:
            Numbers added (``ok``) and refused (``errors``).

        Raises:
            OxiSmsError: Code 666 (``INVALID_ARGUMENT``) if the list is empty (no request is sent), 400 if no
                number is valid, or any other error of the API.
        """
        return self._update("POST", phone_numbers)

    def remove_from_bouncelist(self, phone_numbers: str | Iterable[str]) -> ListUpdateResult:
        """Remove phone numbers from your bounce list (``DELETE /bouncelist``).

        Args:
            phone_numbers: One number, a list of numbers, or numbers separated by ``;``.

        Returns:
            Numbers removed (``ok``) and refused (``errors``).

        Raises:
            OxiSmsError: Code 666 (``INVALID_ARGUMENT``) if the list is empty (no request is sent), or any error
                of the API.
        """
        return self._update("DELETE", phone_numbers)
