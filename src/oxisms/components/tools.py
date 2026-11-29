"""Tools: phone number analysis, URL shortener, health check of the API."""

from __future__ import annotations

from collections.abc import Iterable

from ..objects import PhoneNumberInfo, ShortenedUrl
from ._base import Component, phone_number_list


class ToolsAPI(Component):
    """Tools: phone number analysis, URL shortener, health check of the API.

    Reached with ``client.tools_api``. API routes: https://api.oxisms.com/doc/#/tools
    """

    def is_api_healthy(self) -> bool:
        """True if the API answers (``GET /health``, plain text "OK", no authentication needed).

        Only tells that the API is up: use ``user_api.get_user()`` to check your credentials.

        Raises:
            OxiSmsError: On a network error or if the API answers with an error.
        """
        return self._transport.request("GET", "/health").text.strip() == "OK"

    def get_phone_numbers_info(
        self, phone_numbers: str | Iterable[str], country_code: str = "FR"
    ) -> list[PhoneNumberInfo]:
        """Analyse phone numbers: international and national formats, country, mobile or not (``GET /tools/msisdn``).

        Only the format is checked, not the existence of the number.

        Args:
            phone_numbers: A list of numbers, or numbers separated by ``;``.
            country_code: ISO code of the country the numbers are called from (default ``"FR"``): numbers in
                national format are read as numbers of that country.

        Returns:
            One item per number, in the same order (empty, without request, if no number is given).
        """
        numbers = phone_number_list(phone_numbers)
        if not numbers:
            return []
        # GET only: the numbers can only be given in the URL for this route
        query = {"phonenumbers": ";".join(numbers), "countrycode": country_code}
        result = self._transport.request("GET", "/tools/msisdn", query).json()
        if not isinstance(result, list):
            return []
        return [PhoneNumberInfo.from_json(item) for item in result if isinstance(item, dict)]

    def get_phone_number_info(self, phone_number: str, country_code: str = "FR") -> PhoneNumberInfo | None:
        """Analyse one phone number (``GET /tools/msisdn``).

        Args:
            phone_number: The phone number.
            country_code: ISO code of the country the number is called from (default ``"FR"``).
        """
        infos = self.get_phone_numbers_info([phone_number], country_code)
        return infos[0] if infos else None

    def shorten_url(self, url: str) -> ShortenedUrl:
        """A short URL (up to 17 characters) for a long one (``GET /shortenurl``).

        It also makes safe some URLs refused by mobile operators (other URL shorteners for example).
        Use ``ShortenedUrl.shortened_url_sms`` in your message.
        """
        result = self._transport.request("GET", "/shortenurl", {"url": url}).json()
        if isinstance(result, list):
            # The documentation describes a list: read its first item if the API ever sends one
            result = result[0] if result else None
        return ShortenedUrl.from_json(result)
