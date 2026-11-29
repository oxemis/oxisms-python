"""The single HTTP client shared by all the components of an OxiSmsClient (internal)."""

from __future__ import annotations

import base64
import json
import math
import platform
import time
from collections.abc import Mapping
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, TypeAlias

import httpx

from ._convert import Fields
from ._version import __version__
from .errors import CODE_LIBRARY, REASON_INVALID_RESPONSE, OxiSmsError, invalid_argument

DEFAULT_BASE_URL = "https://api.oxisms.com"
"""URL of the API."""

DEFAULT_TIMEOUT = 30.0
"""Default maximum duration of a request, in seconds."""

DEFAULT_CONNECT_TIMEOUT = 10.0
"""Default maximum duration to connect, in seconds."""

DEFAULT_MAX_RETRIES = 3
"""Default number of retries when the API answers 429 (too many requests)."""

MAX_RETRY_AFTER = 60.0
"""Longest wait accepted on a 429, in seconds: beyond, the error is raised at once."""

USER_AGENT = f"oxisms-python/{__version__} (Python {platform.python_version()})"

QueryValue: TypeAlias = "str | int | float | bool | None"


class ApiResponse:
    """A successful (2xx) answer of the API: status, headers and body."""

    __slots__ = ("content", "headers", "status_code")

    def __init__(self, status_code: int, headers: httpx.Headers, content: bytes) -> None:
        self.status_code = status_code
        self.headers = headers
        self.content = content

    @property
    def text(self) -> str:
        return self.content.decode("utf-8", errors="replace")

    def header(self, name: str) -> str | None:
        """Value of a response header (name compared without case), or None if absent."""
        value: str | None = self.headers.get(name)
        return value

    @property
    def is_empty(self) -> bool:
        """True for "204 No Content" (or an empty body): the API has nothing to return."""
        return self.status_code == 204 or self.content.strip() == b""

    def json(self) -> Any:
        """Decoded JSON body, or None for an empty answer.

        A valid but "empty" JSON value (``[]``, ``0``, ``false``) is returned as is: it is an answer, not an error.
        """
        if self.is_empty:
            return None
        try:
            return json.loads(self.content)
        except ValueError as error:
            raise OxiSmsError(
                "Invalid JSON answer from API : " + self.text,
                CODE_LIBRARY,
                http_status=self.status_code,
                reason=REASON_INVALID_RESPONSE,
                response_body=self.text,
            ) from error


class Transport:
    """Runs the requests of the components.

    - ``Authorization: Basic <base64(login:password)>`` on every request;
    - errors (4xx, 5xx) and network failures become an OxiSmsError;
    - "429 Too Many Requests" is retried (``max_retries`` times), waiting for ``Retry-After``.
    """

    def __init__(
        self,
        login: str,
        password: str,
        *,
        base_url: str | None,
        timeout: float,
        connect_timeout: float,
        max_retries: int,
        user_agent: str | None,
        transport: httpx.BaseTransport | None,
        http_client: httpx.Client | None,
    ) -> None:
        # An invalid option of the client is a programming error: TypeError, as in the JavaScript library
        url = DEFAULT_BASE_URL if base_url is None else base_url
        if not isinstance(url, str) or url.strip() == "":
            raise TypeError("Option 'base_url' must be a non-empty string.")
        self.base_url = url.strip().rstrip("/")

        if isinstance(max_retries, bool) or not isinstance(max_retries, int) or max_retries < 0:
            raise TypeError("Option 'max_retries' must be a positive integer.")
        self.max_retries = max_retries

        for name, value in (("timeout", timeout), ("connect_timeout", connect_timeout)):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise TypeError(f"Option '{name}' must be a positive number of seconds.")

        if http_client is not None and transport is not None:
            raise TypeError("Give either 'transport' or 'http_client', not both.")

        suffix = (user_agent or "").strip()
        self.user_agent = USER_AGENT + (" " + suffix if suffix else "")
        credentials = base64.b64encode(f"{login}:{password}".encode()).decode("ascii")
        self._headers = {
            "Authorization": "Basic " + credentials,
            "User-Agent": self.user_agent,
            "Accept": "application/json",
        }

        if http_client is not None:
            self._http = http_client
            self._owns_http = False
        else:
            self._http = httpx.Client(
                transport=transport,
                timeout=httpx.Timeout(float(timeout), connect=float(connect_timeout)),
                follow_redirects=False,
            )
            self._owns_http = True

    def close(self) -> None:
        """Close the HTTP client, if the library created it."""
        if self._owns_http:
            self._http.close()

    def request(
        self,
        method: str,
        route: str,
        query: Mapping[str, QueryValue] | None = None,
        *,
        json_body: Any = None,
        content: str | None = None,
    ) -> ApiResponse:
        """Run a request and return the successful answer.

        Args:
            method: HTTP verb (GET, POST, DELETE).
            route: Path of the route, e.g. ``"/user"``.
            query: Query parameters (None values are not sent, booleans are sent as "1" / "0").
            json_body: A value to send as JSON (``Content-Type: application/json``).
            content: A body already encoded as JSON.

        Raises:
            OxiSmsError: On an API error (4xx, 5xx) or a network error.
        """
        headers = dict(self._headers)
        body: bytes | None = None
        if json_body is not None:
            try:
                content = json.dumps(json_body, ensure_ascii=False, separators=(",", ":"))
            except (TypeError, ValueError) as error:
                raise invalid_argument("Unable to encode the request as JSON: " + str(error)) from error
        if content is not None:
            try:
                body = content.encode("utf-8")
            except UnicodeEncodeError as error:
                raise invalid_argument(
                    "Unable to encode the request as JSON (is the text valid UTF-8?): " + str(error)
                ) from error
            headers["Content-Type"] = "application/json"

        params = {name: _query_value(value) for name, value in (query or {}).items() if value is not None}
        url = self.base_url + route

        attempt = 0
        while True:
            try:
                response = self._http.request(method, url, params=params, content=body, headers=headers)
            except httpx.HTTPError as error:
                # DNS, timeout, connection refused... : no answer at all
                raise OxiSmsError(
                    f"Network error while calling the OxiSMS API: {error}", 0, is_network_error=True
                ) from error

            status = response.status_code
            if status == 429 and attempt < self.max_retries:
                wait = _retry_after(response)
                if wait is not None:
                    attempt += 1
                    if wait > 0:
                        time.sleep(wait)
                    continue

            if status >= 400:
                raise _error_from_response(response)

            return ApiResponse(status, response.headers, response.content)


def _query_value(value: str | int | float | bool) -> str:
    if isinstance(value, bool):
        return "1" if value else "0"
    return str(value)


def _retry_after(response: httpx.Response) -> float | None:
    """Seconds to wait before retrying a 429, or None if the wait is too long to retry."""
    header = (response.headers.get("Retry-After") or "").strip()
    wait = 1.0
    if header != "":
        try:
            wait = max(0.0, float(header))
        except ValueError:
            try:
                moment = parsedate_to_datetime(header)
                if moment.tzinfo is None:
                    moment = moment.replace(tzinfo=timezone.utc)
                wait = max(0.0, (moment - datetime.now(timezone.utc)).total_seconds())
            except (TypeError, ValueError, IndexError):
                wait = 1.0
    if not math.isfinite(wait) or wait > MAX_RETRY_AFTER:
        return None
    return wait


def _error_from_response(response: httpx.Response) -> OxiSmsError:
    """Error answer of the API: ``{"Code": 400, "Message": "...", "Reason": "...", "Details": [...]}``."""
    status = response.status_code
    body = response.content.decode("utf-8", errors="replace")
    message = f"{status} {response.reason_phrase}".strip()
    code = status
    reason: str | None = None
    details: Any = None

    try:
        data = json.loads(response.content) if response.content.strip() else None
    except ValueError:
        data = None
    if isinstance(data, dict):
        fields = Fields(data)
        api_message = fields.opt_text("Message")
        if api_message:
            message = api_message
        api_code = fields.opt_integer("Code")
        if api_code is not None:
            code = api_code
        reason = fields.opt_text("Reason")
        api_details = fields.get("Details")
        if isinstance(api_details, (list, dict)):
            details = api_details

    return OxiSmsError(message, code, http_status=status, reason=reason, details=details, response_body=body)
