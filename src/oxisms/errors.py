"""The only exception raised by the library for an API or network error."""

from __future__ import annotations

from typing import Any, ClassVar

REASON_UNKNOWN_MERGE_FIELDS = "UNKNOWN_MERGE_FIELDS"
"""Reason sent by /send and /cost when the message uses merge fields that some recipients lack."""

REASON_INVALID_ARGUMENT = "INVALID_ARGUMENT"
"""An argument given to the library is invalid, detected before any request (code 666)."""

REASON_INVALID_RESPONSE = "INVALID_RESPONSE"
"""The API answered something that is not valid JSON (code 666)."""

CODE_LIBRARY = 666
"""Code of the errors detected by the library itself (reasons ``INVALID_ARGUMENT`` and ``INVALID_RESPONSE``)."""


class OxiSmsError(Exception):
    """An error of the OxiSMS API, or a network error.

    Attributes:
        message: The message sent by the API (in English), or a description of the network error.
        code: The error code sent by the API, which is the HTTP status (400, 401, 403, 404, 406...);
            0 for a network error, 666 (``CODE_LIBRARY``) for an error detected by the library.
        http_status: The HTTP status of the response, None when no response was received.
        reason: The machine-readable reason sent by the API (e.g. ``"UNKNOWN_MERGE_FIELDS"`` when a merge
            field of the message is missing for some recipients); for an error detected by the library (code
            666), ``"INVALID_ARGUMENT"`` (an invalid argument, before any request) or ``"INVALID_RESPONSE"`` (an
            answer that is not valid JSON); None otherwise (HTTP error without reason, network error).
        details: The details that come with the reason (decoded JSON), e.g. for ``UNKNOWN_MERGE_FIELDS``:
            ``[{"Field": "FirstName", "MissingFor": 12}]``.
        response_body: The raw body of the response, None when no response was received.
        is_network_error: True when no answer was received (DNS error, timeout, connection refused...);
            the original exception is then in ``__cause__``.
    """

    REASON_UNKNOWN_MERGE_FIELDS: ClassVar[str] = REASON_UNKNOWN_MERGE_FIELDS
    REASON_INVALID_ARGUMENT: ClassVar[str] = REASON_INVALID_ARGUMENT
    REASON_INVALID_RESPONSE: ClassVar[str] = REASON_INVALID_RESPONSE
    CODE_LIBRARY: ClassVar[int] = CODE_LIBRARY

    def __init__(
        self,
        message: str,
        code: int = 0,
        *,
        http_status: int | None = None,
        reason: str | None = None,
        details: Any = None,
        response_body: str | None = None,
        is_network_error: bool = False,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.http_status = http_status
        self.reason = reason
        self.details = details
        self.response_body = response_body
        self.is_network_error = is_network_error

    def __str__(self) -> str:
        return self.message

    def __repr__(self) -> str:
        return f"OxiSmsError({self.message!r}, code={self.code!r}, reason={self.reason!r})"


def invalid_argument(message: str) -> OxiSmsError:
    """An invalid argument, detected by the library before any request (code 666, reason INVALID_ARGUMENT)."""
    return OxiSmsError(message, CODE_LIBRARY, reason=REASON_INVALID_ARGUMENT)
