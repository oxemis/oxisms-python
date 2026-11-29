"""The message to send (JSON body of ``POST /send`` and ``POST /cost``)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, ClassVar

from .errors import invalid_argument

ENCODING_AUTO = "auto"
"""Let OxiSMS choose, for each recipient, the cheapest encoding able to carry the text (default)."""
ENCODING_GSM = "gsm"
"""GSM 03.38 alphabet: 160 characters per SMS (153 per part for long messages)."""
ENCODING_UNICODE = "unicode"
"""Unicode (emojis, all accents...): 70 characters per SMS (67 per part for long messages)."""

STRATEGY_COMMERCIAL = "commercial"
"""Marketing messages (default): postponed outside the hours allowed by the law."""
STRATEGY_NOTIFICATION = "notification"
"""Notifications (password reset, two-factor code...): sent at once, at any time."""

_ENCODINGS = (ENCODING_AUTO, ENCODING_GSM, ENCODING_UNICODE)
_STRATEGIES = (STRATEGY_COMMERCIAL, STRATEGY_NOTIFICATION)


@dataclass(frozen=True)
class Recipient:
    """A recipient of a Message: a phone number and, optionally, meta data for the merge fields.

    Attributes:
        phone_number: Phone number, preferably in international format (``"+33601020304"`` or
            ``"33601020304"``); a French national number (``"0601020304"``) is also accepted. Spaces, dots and
            ``+`` are removed by the API.
        metadata: Meta data of the recipient, used to customize the message: with ``{"Name": "Joe"}``,
            ``{{Name}}`` in the text becomes ``Joe`` for this recipient.
    """

    phone_number: str = ""
    metadata: Mapping[str, Any] | None = None


def format_datetime(moment: datetime) -> str:
    """An instant as sent to the API (RFC 3339, e.g. ``"2026-12-01T10:00:00+01:00"``).

    A naive datetime (without time zone) is read as the local time of your computer.
    """
    if moment.tzinfo is None or moment.utcoffset() is None:
        moment = moment.astimezone()
    return moment.isoformat(timespec="seconds")


@dataclass
class Message:
    """A message to send, with its recipients and options (https://api.oxisms.com/doc/#/send/post_send).

    Give the options as keyword arguments, or set the attributes; ``add_recipient()`` returns the message, so
    that calls can be chained::

        message = Message(text="Hi {{Name}}!").add_recipient("+33600000001", {"Name": "Joe"})

    Attributes:
        text: The text of the message (UTF-8). Every ``{{Name}}`` is replaced by the meta data ``Name`` of each
            recipient; the sending is refused (OxiSmsError with reason ``UNKNOWN_MERGE_FIELDS``) if a merge
            field is missing for some recipients.
        recipients: The recipients.
        sender: The name displayed as sender (None: a short code, like 36111, is used). Either an alphanumeric
            sender, 3 to 11 characters (letters A-Z, digits and spaces) with at least one letter, which MUST first
            be added to your senders and validated (see ``senders_api``); or a numeric sender, 3 to 15 digits (an
            optional leading ``+`` is accepted). Some networks don't accept a custom sender (a short code is then
            used), and with the commercial strategy an unsubscribe mention is added to your message ("STOP au
            36111" for example). A custom sender can't be used with ``allow_reply``.
        campaign_name: Groups your sendings in your history and statistics; never shown to your recipients.
        scheduled_datetime: When to send the message (None: at once). At least 5 minutes away and no more than
            90 days away. A naive datetime is read as the local time of your computer.
        encoding: ``ENCODING_AUTO`` (default: GSM when the text allows it, Unicode otherwise), ``ENCODING_GSM``
            (characters outside the GSM alphabet are replaced or lost) or ``ENCODING_UNICODE`` (fewer characters
            per SMS, so a higher cost). See https://faq.oxemis.com/en/faq/oxisms/what-is-encoding/
        strategy: ``STRATEGY_COMMERCIAL`` (default) for all commercial communications, i.e. messages that
            promote your activities or events, even free ones: as required by the law, they are not sent after
            9:00 p.m., before 8:00 a.m., on Sundays and on public holidays, but automatically postponed to the
            next allowed period (in the time zone of the recipient). ``STRATEGY_NOTIFICATION`` for all other
            messages (password reset, two-factor authentication...). Sending marketing messages with the
            notification strategy will probably get your account locked.
        vocalization: When the SMS is received by a French landline, it is read to your recipient.
        max_credits_per_sending: The maximum number of credits you accept to spend for this sending (None: no
            limit). If the sending would cost more, it is refused (OxiSmsError, code 406).
        allow_duplicates: Allow the same phone number more than once. If False (default), a sending with
            duplicates is refused (OxiSmsError, code 403).
        allow_reply: Allow your recipients to reply; read their replies with ``tracking_api.get_replies*()``.
            Can't be used with a custom sender (the sending is refused, code 400).

    Raises:
        OxiSmsError: Code 666, reason ``INVALID_ARGUMENT``, if ``encoding`` or ``strategy`` is not one of the
            constants (case is ignored).
    """

    ENCODING_AUTO: ClassVar[str] = ENCODING_AUTO
    ENCODING_GSM: ClassVar[str] = ENCODING_GSM
    ENCODING_UNICODE: ClassVar[str] = ENCODING_UNICODE
    STRATEGY_COMMERCIAL: ClassVar[str] = STRATEGY_COMMERCIAL
    STRATEGY_NOTIFICATION: ClassVar[str] = STRATEGY_NOTIFICATION

    text: str = ""
    recipients: list[Recipient] = field(default_factory=list)
    sender: str | None = None
    campaign_name: str = ""
    scheduled_datetime: datetime | None = None
    encoding: str = ENCODING_AUTO
    strategy: str = STRATEGY_COMMERCIAL
    vocalization: bool = False
    max_credits_per_sending: int | None = None
    allow_duplicates: bool = False
    allow_reply: bool = False

    def __setattr__(self, name: str, value: Any) -> None:
        if name == "encoding":
            value = _choice(value, _ENCODINGS, "encoding", "ENCODING_AUTO, ENCODING_GSM or ENCODING_UNICODE")
        elif name == "strategy":
            value = _choice(value, _STRATEGIES, "strategy", "STRATEGY_COMMERCIAL or STRATEGY_NOTIFICATION")
        object.__setattr__(self, name, value)

    def add_recipient(self, recipient: Recipient | str, metadata: Mapping[str, Any] | None = None) -> Message:
        """Add a recipient: a Recipient, or a phone number with its optional meta data. Returns the message."""
        if isinstance(recipient, Recipient):
            if metadata is not None:
                recipient = Recipient(recipient.phone_number, metadata)
            self.recipients.append(recipient)
        else:
            self.recipients.append(Recipient(recipient, metadata))
        return self

    def to_dict(self) -> dict[str, Any]:
        """The JSON body sent to the API (https://api.oxisms.com/doc/#/send/post_send)."""
        options: dict[str, Any] = {}
        if self.campaign_name:
            options["CampaignName"] = self.campaign_name
        if self.scheduled_datetime is not None:
            options["ScheduledDateTime"] = format_datetime(self.scheduled_datetime)
        if self.max_credits_per_sending is not None:
            options["MaxCreditsPerSending"] = self.max_credits_per_sending
        options["Encoding"] = self.encoding
        options["Strategy"] = self.strategy
        options["Vocalization"] = bool(self.vocalization)
        options["AllowDuplicates"] = bool(self.allow_duplicates)

        message: dict[str, Any] = {"Sender": self.sender, "Text": self.text}
        if self.allow_reply:
            message["AllowReply"] = True

        # A new object for each recipient: the meta data of a recipient is never given to the next one
        recipients: list[dict[str, Any]] = []
        for recipient in self.recipients:
            item: dict[str, Any] = {"PhoneNumber": recipient.phone_number}
            if recipient.metadata:
                item["MetaData"] = dict(recipient.metadata)
            recipients.append(item)

        return {"Options": options, "Message": message, "Recipients": recipients}


def _choice(value: object, allowed: tuple[str, ...], name: str, constants: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"The {name} must be a string ({constants}).")
    if value.lower() not in allowed:
        raise invalid_argument(f"Invalid {name} {value!r} (must be {constants}).")
    return value.lower()
