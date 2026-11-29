"""Objects built from the JSON answers of the API.

Every object is a frozen dataclass. ``from_json()`` builds it from a decoded JSON answer: field names are
compared without case, unknown fields are ignored, and a missing or unexpected value gives the default value
(never an exception). Instants are ``datetime`` objects with their time zone; calendar days are ``date`` objects.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, ClassVar

from ._convert import Fields, split_list, to_list, to_str, to_text
from ._timezone import paris_day

# --- Values of the API -------------------------------------------------------------------------------------

STATE_DELIVERED = "delivered"
"""Status state: the message reached the handset."""
STATE_PENDING = "pending"
"""Status state: still on its way (including messages with no delivery receipt yet, and scheduled ones)."""
STATE_FAILED = "failed"
"""Status state: the message will not be delivered."""
STATE_UNKNOWN = "unknown"
"""Status state: the status could not be classified (e.g. a cancelled scheduling)."""

FILTERED_UNSUBSCRIBED = "Blacklist"
"""Filtered recipient: the number is in your unsubscribe list."""
FILTERED_BOUNCED = "Bouncelist"
"""Filtered recipient: the number is in your bounce list (invalid number)."""
FILTERED_NOT_COVERED = "Destination not covered"
"""Filtered recipient: the destination country is not covered."""

EXCLUSION_SOURCE_SMS = "sms"
"""Unsubscribe list: the recipient answered STOP (or used the unsubscribe link) after one of your messages."""
EXCLUSION_SOURCE_DETECTED = "detected"
"""Bounce list: detected automatically after failed deliveries."""
EXCLUSION_SOURCE_MANUAL = "manual"
"""Both lists: added manually (in the application or with the API)."""

ENTRY_TYPE_CAMPAIGN = "Campaign"
"""History entry: a campaign, sent from the OxiSMS software or from the OxiSMS web application."""
ENTRY_TYPE_API = "API"
"""History entry: a sending made by your own program through the API."""
ENTRY_SOURCE_SOFTWARE = "SOFTWARE"
"""History entry: sent from the OxiSMS software installed on a computer."""
ENTRY_SOURCE_APP = "APP"
"""History entry: sent from the OxiSMS web application (sms.oxemis.com)."""
ENTRY_SOURCE_API = "API"
"""History entry: sent by your own program through the API."""


# --- Account -----------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Rate:
    """Cost of one SMS sent to a destination (``User.rates``).

    Attributes:
        country: Name of the destination (e.g. ``"Belgium"``).
        country_code: International dialing code, as a string (e.g. ``"32"``).
        cost: Cost, in credits, of each SMS sent to this destination (e.g. ``1.7``).
    """

    country: str | None = None
    country_code: str | None = None
    cost: float | None = None

    @classmethod
    def from_json(cls, data: object) -> Rate:
        f = Fields(data)
        return cls(country=f.opt_text("Country"), country_code=f.opt_text("CountryCode"), cost=f.opt_number("Cost"))


@dataclass(frozen=True)
class User:
    """Your OxiSMS account (``GET /user``, https://api.oxisms.com/doc/#/user).

    Attributes:
        company_name: Name of the company or the organization.
        credits: Remaining credits (may have decimals: some destinations cost 1.7 credits).
        credits_valid_before: Last day of validity of your credits, INCLUDED (a calendar day in Paris time),
            or None if your credits do not expire. The credits can still be used during that whole day: use
            ``is_credits_valid_on()`` rather than comparing this day with the current time.
        rates: Cost of one SMS, per destination.
    """

    company_name: str = ""
    credits: float = 0.0
    credits_valid_before: date | None = None
    rates: tuple[Rate, ...] = ()

    @classmethod
    def from_json(cls, data: object) -> User:
        f = Fields(data)
        return cls(
            company_name=f.text("CompanyName"),
            credits=f.number("Credits"),
            credits_valid_before=f.day("CreditsValidBefore"),
            rates=tuple(Rate.from_json(rate) for rate in f.items("Rates") if isinstance(rate, dict)),
        )

    def is_credits_valid_on(self, day: date | datetime | None = None) -> bool:
        """True if the credits can be used on this day (today by default), the last day of validity included.

        Days are compared in Paris time: a datetime is converted to its day in Paris (a naive datetime is read
        as local time), a date is used as is.
        """
        if self.credits_valid_before is None:
            return True
        return paris_day(day) <= self.credits_valid_before

    def get_rate_for_country_code(self, country_code: int | str) -> float | None:
        """Cost, in credits, of one SMS sent to this dialing code (``33`` or ``"+33"``), None if not covered."""
        wanted = str(country_code).strip().lstrip("+")
        for rate in self.rates:
            if rate.country_code is not None and rate.country_code.strip().lstrip("+") == wanted:
                return rate.cost
        return None


# --- Sending -----------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class SendingRecipient:
    """One recipient in the answer of /send or /cost (lists ``OK``, ``Filtered`` and ``Invalid``).

    Attributes:
        phone_number: Phone number as you gave it.
        msisdn: Phone number in international MSISDN format (e.g. ``"33601020304"``).
        is_valid_format: True if the format of the number is valid.
        is_mobile: True if the number is a mobile phone.
        country_code: International dialing code (e.g. ``"33"``).
        country_iso: ISO code of the country (e.g. ``"FR"``).
        metadata: Meta data you gave for this recipient (merge fields), or None.
        token: Unique ID of the message (only in the ``OK`` list of /send), to follow it with ``tracking_api``.
        encoding: Encoding selected for this recipient, ``"gsm"`` or ``"unicode"`` (only in the ``OK`` list).
        cost: Cost, in credits, of the message for this recipient (only in the ``OK`` list).
        text_message: Text sent to this recipient, merge fields replaced (only in the ``OK`` list).
        filtered_reason: Why the recipient was filtered (only in the ``Filtered`` list): one of the
            ``FILTERED_*`` constants.
    """

    FILTERED_UNSUBSCRIBED: ClassVar[str] = FILTERED_UNSUBSCRIBED
    FILTERED_BOUNCED: ClassVar[str] = FILTERED_BOUNCED
    FILTERED_NOT_COVERED: ClassVar[str] = FILTERED_NOT_COVERED

    phone_number: str = ""
    msisdn: str | None = None
    is_valid_format: bool = False
    is_mobile: bool = False
    country_code: str | None = None
    country_iso: str | None = None
    metadata: dict[str, Any] | None = None
    token: str | None = None
    encoding: str | None = None
    cost: float | None = None
    text_message: str | None = None
    filtered_reason: str | None = None

    @classmethod
    def from_json(cls, data: object) -> SendingRecipient:
        f = Fields(data)
        return cls(
            phone_number=f.text("PhoneNumber"),
            msisdn=f.opt_text("MSISDN"),
            is_valid_format=f.flag("IsValidFormat"),
            is_mobile=f.flag("IsMobile"),
            country_code=f.opt_text("CountryCode"),
            country_iso=f.opt_text("CountryISO"),
            metadata=f.mapping("MetaData"),
            token=f.opt_text("Token"),
            encoding=f.opt_text("Encoding"),
            cost=f.opt_number("Cost"),
            text_message=f.opt_text("TextMessage"),
            filtered_reason=f.opt_text("FilteredReason"),
        )


def _recipients(value: list[Any]) -> tuple[SendingRecipient, ...]:
    return tuple(SendingRecipient.from_json(item) for item in value if isinstance(item, dict))


@dataclass(frozen=True)
class Sending:
    """Answer of ``POST /send`` and of ``POST /cost`` (https://api.oxisms.com/doc/#/send/post_send).

    Attributes:
        sending_id: ID of the sending, to follow it with ``tracking_api``. None when nothing was sent:
            no valid recipient left, or answer of /cost.
        total_cost: Total cost of the sending, in credits.
        ok_recipients: Valid recipients, who will receive the message (with their token, encoding, cost and text).
        filtered_recipients: Recipients removed because they are in your unsubscribe or bounce list, or because
            their destination is not covered (see ``SendingRecipient.filtered_reason``).
        invalid_recipients: Recipients whose phone number is not valid.
        credits: Your remaining credits (answer of /cost only, None otherwise).
        insufficient_credits: True if the cost exceeds your remaining credits, so that /send would refuse the
            sending (answer of /cost only, None otherwise).
    """

    sending_id: str | None = None
    total_cost: float = 0.0
    ok_recipients: tuple[SendingRecipient, ...] = ()
    filtered_recipients: tuple[SendingRecipient, ...] = ()
    invalid_recipients: tuple[SendingRecipient, ...] = ()
    credits: float | None = None
    insufficient_credits: bool | None = None

    @classmethod
    def from_json(cls, data: object) -> Sending:
        f = Fields(data)
        return cls(
            sending_id=f.opt_text("SendingId"),
            total_cost=f.number("TotalCost"),
            ok_recipients=_recipients(f.items("OK")),
            filtered_recipients=_recipients(f.items("Filtered")),
            invalid_recipients=_recipients(f.items("Invalid")),
            credits=f.opt_number("Credits"),
            insufficient_credits=f.opt_flag("InsufficientCredits"),
        )


@dataclass(frozen=True)
class ScheduledSending:
    """A sending scheduled for later (``GET /scheduled``, https://api.oxisms.com/doc/#/send/get_scheduled).

    Attributes:
        sending_id: ID of the sending (to cancel it with ``send_api.delete_scheduled()``).
        scheduled_datetime: Scheduled date and time (None if the API did not give it).
        nb_sms: Number of messages (recipients).
        cost: Total cost of the sending, in credits (given back if you cancel it).
        message: The message that will be sent (for a customized message, one of the messages).
        campaign: Name of the campaign of the sending (empty if none was given).
    """

    sending_id: str = ""
    scheduled_datetime: datetime | None = None
    nb_sms: int = 0
    cost: float = 0.0
    message: str = ""
    campaign: str = ""

    @classmethod
    def from_json(cls, data: object) -> ScheduledSending:
        f = Fields(data)
        return cls(
            sending_id=f.text("SendingId"),
            scheduled_datetime=f.instant("ScheduledDateTime"),
            nb_sms=f.integer("NbSMS"),
            cost=f.number("Cost"),
            message=f.text("Message"),
            campaign=f.text("Campaign"),
        )


# --- Senders and list updates ------------------------------------------------------------------------------


@dataclass(frozen=True)
class Senders:
    """Your custom senders, by status (``GET /senders``, https://api.oxisms.com/doc/#/senders).

    Attributes:
        validated: Senders validated by our team: they can be used as ``Message.sender``.
        pending: Senders waiting for the validation of our team: they can't be used yet.
        blocked: Senders refused by our team (contact the support to know why).
    """

    validated: tuple[str, ...] = ()
    pending: tuple[str, ...] = ()
    blocked: tuple[str, ...] = ()

    @classmethod
    def from_json(cls, data: object) -> Senders:
        f = Fields(data)
        return cls(validated=f.strings("OK"), pending=f.strings("PENDING"), blocked=f.strings("BLOCKED"))

    def is_validated(self, sender: str) -> bool:
        """True if this sender is validated and can be used (names compared without case)."""
        wanted = sender.casefold()
        return any(validated.casefold() == wanted for validated in self.validated)


@dataclass(frozen=True)
class ListUpdateResult:
    """Result of an addition or a removal (``{"OK": [...], "ERRORS": ...}``): senders (/senders),
    unsubscribe list (/blacklist) and bounce list (/bouncelist).

    The API answers "200 OK" even when some items were refused: check ``is_success`` or ``errors``.

    Attributes:
        ok: Items (phone numbers or senders) that were added or removed.
        errors: Items that were refused, each with the reason when the API gives one (an empty string
            otherwise), e.g. ``{"My Sender": "Invalid sender: must be alphanumeric, no spaces, ..."}`` for a
            sender, ``{"12": ""}`` for a refused phone number.
    """

    ok: tuple[str, ...] = ()
    errors: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_json(cls, data: object) -> ListUpdateResult:
        f = Fields(data)
        raw = f.get("ERRORS")
        errors: dict[str, str] = {}
        if isinstance(raw, dict):
            errors = {str(key): to_text(value) for key, value in raw.items()}
        elif isinstance(raw, list):
            errors = {to_text(item): "" for item in raw}
        return cls(ok=f.strings("OK"), errors=errors)

    @property
    def is_success(self) -> bool:
        """True if every item was accepted (no error)."""
        return len(self.errors) == 0


# --- Unsubscribe and bounce lists --------------------------------------------------------------------------


@dataclass(frozen=True)
class ExclusionEntry:
    """A phone number of your unsubscribe list (``GET /blacklist``) or of your bounce list (``GET /bouncelist``).

    Attributes:
        id: Internal ID of the entry: give the highest one you know as ``last_id`` to get only the newer entries.
        phone_number: Phone number, in international MSISDN format (e.g. ``"33601020304"``).
        date_added: When the number was added (only with details, None if not known yet).
        source: How the number got there (only with details, None if not known yet): one of the ``SOURCE_*``
            constants.
    """

    SOURCE_SMS: ClassVar[str] = EXCLUSION_SOURCE_SMS
    SOURCE_DETECTED: ClassVar[str] = EXCLUSION_SOURCE_DETECTED
    SOURCE_MANUAL: ClassVar[str] = EXCLUSION_SOURCE_MANUAL

    id: int = 0
    phone_number: str = ""
    date_added: datetime | None = None
    source: str | None = None

    @classmethod
    def from_json(cls, data: object) -> ExclusionEntry:
        f = Fields(data)
        return cls(
            id=f.integer("Id"),
            phone_number=f.text("PhoneNumber"),
            date_added=f.instant("DateAdded"),
            source=f.opt_text("Source"),
        )


@dataclass(frozen=True)
class ExclusionList:
    """Entries of your unsubscribe list or of your bounce list. Can be iterated and measured with ``len()``.

    Attributes:
        entries: The entries, in the order of the API.
        details_complete: True when every entry carries its details (date added and source), False when some
            could not be retrieved yet (their ``date_added`` and ``source`` are None: ask again later), None when
            the details were not requested.
    """

    entries: tuple[ExclusionEntry, ...] = ()
    details_complete: bool | None = None

    @property
    def last_id(self) -> int | None:
        """Highest ID of the list (to give as ``last_id`` next time), or None if the list is empty."""
        return max((entry.id for entry in self.entries), default=None)

    def __iter__(self) -> Iterator[ExclusionEntry]:
        return iter(self.entries)

    def __len__(self) -> int:
        return len(self.entries)


# --- Tracking ----------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class MessageStatus:
    """Delivery status of one message (``GET /status``, https://api.oxisms.com/doc/#/tracking/get_status).

    Attributes:
        sending_id: ID of the sending (returned by ``send_api.send()``).
        token: ID of the message (``SendingRecipient.token`` in the answer of ``send()``).
        sender: Sender of the message, if one was given.
        recipient: Phone number of the recipient (MSISDN format, e.g. ``"33601020304"``).
        message: Text sent.
        status_code: Detailed code of the status (see ``tracking_api.get_status_list()``). Prefer ``status_state``.
        status_desc: Description of the status, in English.
        status_desc_fr: Description of the status, in French.
        status_state: Meaning of the status: one of the ``STATE_*`` constants (``"delivered"``, ``"pending"``,
            ``"failed"``, ``"unknown"``).
        status_updated_on: Date and time of the last status update, or None.
        sent_on: Date and time the message was sent, or None if it is still scheduled.
        scheduled_date: Scheduled date and time, or None if the message was not scheduled.
    """

    STATE_DELIVERED: ClassVar[str] = STATE_DELIVERED
    STATE_PENDING: ClassVar[str] = STATE_PENDING
    STATE_FAILED: ClassVar[str] = STATE_FAILED
    STATE_UNKNOWN: ClassVar[str] = STATE_UNKNOWN

    sending_id: str = ""
    token: str = ""
    sender: str | None = None
    recipient: str = ""
    message: str = ""
    status_code: int | None = None
    status_desc: str | None = None
    status_desc_fr: str | None = None
    status_state: str = STATE_UNKNOWN
    status_updated_on: datetime | None = None
    sent_on: datetime | None = None
    scheduled_date: datetime | None = None

    @classmethod
    def from_json(cls, data: object) -> MessageStatus:
        f = Fields(data)
        return cls(
            sending_id=f.text("SendingId"),
            token=f.text("Token"),
            sender=f.opt_text("Sender"),
            recipient=f.text("Recipient"),
            message=f.text("Message"),
            status_code=f.opt_integer("StatusCode"),
            status_desc=f.opt_text("StatusDesc"),
            status_desc_fr=f.opt_text("StatusDescFr"),
            status_state=f.text("StatusState", default=STATE_UNKNOWN),
            status_updated_on=f.instant("StatusUpdatedOn"),
            sent_on=f.instant("SentOn"),
            scheduled_date=f.instant("ScheduledDate"),
        )

    @property
    def is_delivered(self) -> bool:
        return self.status_state == STATE_DELIVERED

    @property
    def is_failed(self) -> bool:
        return self.status_state == STATE_FAILED

    @property
    def is_pending(self) -> bool:
        return self.status_state == STATE_PENDING


@dataclass(frozen=True)
class StatusPage:
    """One page of statuses over a period (``GET /status?start=&end=``), in the order of the sendings.

    When ``has_more`` is True, ask for the next page with the same period and ``after=next_after``
    (``tracking_api.get_status_page()``), or let ``tracking_api.get_status_for_period()`` do it for you.

    Attributes:
        statuses: The statuses of this page.
        next_after: Value to give as ``after`` to get the next page (the ``X-Next-After`` header), None on the
            last page.
    """

    statuses: tuple[MessageStatus, ...] = ()
    next_after: int | None = None

    @property
    def has_more(self) -> bool:
        """True if more statuses remain after this page."""
        return self.next_after is not None

    def __iter__(self) -> Iterator[MessageStatus]:
        return iter(self.statuses)

    def __len__(self) -> int:
        return len(self.statuses)


@dataclass(frozen=True)
class StatusDefinition:
    """A possible status of a message (``GET /status/list``, https://api.oxisms.com/doc/#/tracking/get_status_list).

    Attributes:
        status_code: Code of the status (``MessageStatus.status_code``).
        status_desc: Short description, in English.
        status_desc_detail: Long description, in English.
        status_desc_fr: Short description, in French.
        status_desc_detail_fr: Long description, in French.
    """

    status_code: int | None = None
    status_desc: str = ""
    status_desc_detail: str = ""
    status_desc_fr: str = ""
    status_desc_detail_fr: str = ""

    @classmethod
    def from_json(cls, data: object) -> StatusDefinition:
        f = Fields(data)
        return cls(
            status_code=f.opt_integer("StatusCode"),
            status_desc=f.text("StatusDesc"),
            status_desc_detail=f.text("StatusDescDetail"),
            status_desc_fr=f.text("StatusDescFr"),
            status_desc_detail_fr=f.text("StatusDescDetailFr"),
        )


@dataclass(frozen=True)
class Reply:
    """A reply sent by one of your recipients (``GET /replies``, https://api.oxisms.com/doc/#/tracking/get_replies).

    Only for messages sent with ``Message.allow_reply = True``.

    Attributes:
        sending_id: ID of the sending the reply answers.
        token: ID of the message the reply answers.
        from_: Phone number of the recipient who replied (MSISDN format, e.g. ``"33601020304"``).
        message: Text of the reply.
        received_on: Date and time the reply was received.
    """

    sending_id: str = ""
    token: str = ""
    from_: str = ""
    message: str = ""
    received_on: datetime | None = None

    @classmethod
    def from_json(cls, data: object) -> Reply:
        f = Fields(data)
        return cls(
            sending_id=f.text("SendingId"),
            token=f.text("Token"),
            from_=f.text("From"),
            message=f.text("Message"),
            received_on=f.instant("ReceivedOn"),
        )


@dataclass(frozen=True)
class SendingStatistics:
    """Delivery counters of one sending (``GET /statistics``, https://api.oxisms.com/doc/#/tracking/get_statistics).

    The counters use the same states as ``MessageStatus.status_state``. Messages scheduled but not sent yet are
    only counted in ``nb_scheduled``.

    Attributes:
        sending_id: ID of the sending.
        campaign_id: ID of the campaign the sending belongs to.
        nb_messages: Number of messages of the sending (recipients, not SMS parts).
        nb_delivered: Messages delivered to the recipient.
        nb_failed: Messages that will not be delivered.
        nb_pending: Messages still on their way, including those with no delivery receipt yet.
        nb_scheduled: Messages scheduled for a future date, not sent yet.
        nb_cancelled: Messages whose scheduling was cancelled.
        total_cost: Total cost of the sending, in credits.
        first_sent_on: Date and time of the first message sent, or None.
        last_status_on: Date and time of the most recent status update, or None if none was received yet.
    """

    sending_id: str = ""
    campaign_id: str | None = None
    nb_messages: int = 0
    nb_delivered: int = 0
    nb_failed: int = 0
    nb_pending: int = 0
    nb_scheduled: int = 0
    nb_cancelled: int = 0
    total_cost: float = 0.0
    first_sent_on: datetime | None = None
    last_status_on: datetime | None = None

    @classmethod
    def from_json(cls, data: object) -> SendingStatistics:
        f = Fields(data)
        return cls(
            sending_id=f.text("SendingId"),
            campaign_id=f.opt_text("CampaignId"),
            nb_messages=f.integer("NbMessages"),
            nb_delivered=f.integer("NbDelivered"),
            nb_failed=f.integer("NbFailed"),
            nb_pending=f.integer("NbPending"),
            nb_scheduled=f.integer("NbScheduled"),
            nb_cancelled=f.integer("NbCancelled"),
            total_cost=f.number("TotalCost"),
            first_sent_on=f.instant("FirstSentOn"),
            last_status_on=f.instant("LastStatusOn"),
        )


@dataclass(frozen=True)
class StatisticsTotals:
    """Sum of the counters of several sendings (``StatisticsResult.totals``)."""

    nb_messages: int = 0
    nb_delivered: int = 0
    nb_failed: int = 0
    nb_pending: int = 0
    nb_scheduled: int = 0
    nb_cancelled: int = 0
    total_cost: float = 0.0


@dataclass(frozen=True)
class StatisticsResult:
    """Answer of ``GET /statistics``: one ``SendingStatistics`` per sending. Can be iterated and measured.

    Attributes:
        sendings: Statistics of each sending found.
        start_date: Start of the period actually used by the API (period mode only, None otherwise).
        end_date: End of the period actually used by the API (period mode only, None otherwise).
        sending_ids_not_found: Requested sending IDs with no result (unknown, deleted, or belonging to another
            account).
    """

    sendings: tuple[SendingStatistics, ...] = ()
    start_date: datetime | None = None
    end_date: datetime | None = None
    sending_ids_not_found: tuple[str, ...] = ()

    @classmethod
    def from_json(cls, data: object) -> StatisticsResult:
        f = Fields(data)
        query = Fields(f.get("query"))
        raw_not_found = f.get("SendingIdsNotFound")
        not_found = split_list(raw_not_found if isinstance(raw_not_found, list) else to_str(raw_not_found), ",")
        return cls(
            sendings=tuple(SendingStatistics.from_json(item) for item in f.items("data") if isinstance(item, dict)),
            start_date=query.instant("x-startdate"),
            end_date=query.instant("x-enddate"),
            sending_ids_not_found=tuple(not_found),
        )

    @property
    def totals(self) -> StatisticsTotals:
        """Sum of the counters of all the sendings."""
        return StatisticsTotals(
            nb_messages=sum(s.nb_messages for s in self.sendings),
            nb_delivered=sum(s.nb_delivered for s in self.sendings),
            nb_failed=sum(s.nb_failed for s in self.sendings),
            nb_pending=sum(s.nb_pending for s in self.sendings),
            nb_scheduled=sum(s.nb_scheduled for s in self.sendings),
            nb_cancelled=sum(s.nb_cancelled for s in self.sendings),
            total_cost=float(sum(s.total_cost for s in self.sendings)),
        )

    def __iter__(self) -> Iterator[SendingStatistics]:
        return iter(self.sendings)

    def __len__(self) -> int:
        return len(self.sendings)


# --- History -----------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class HistoryEntry:
    """A sending made on your account (``GET /history``, https://api.oxisms.com/doc/#/history/get_history).

    Attributes:
        sending_id: ID of the sending.
        sent_on: When OxiSMS received the sending (not when the messages were delivered: see ``tracking_api``).
        scheduled_date: Scheduled date and time, or None if the sending was not scheduled.
        sender: Sender of the messages, if one was given.
        total_recipients: Number of recipients.
        total_cost: Total cost of the sending, in credits.
        campaign: Name of the campaign (``"API"`` if none was given).
        sample_message: One of the messages of the sending (for a customized message, one of the versions).
        type: What the sending is: ``TYPE_CAMPAIGN`` (``"Campaign"``) or ``TYPE_API`` (``"API"``).
        source: Which tool the sending was made with: ``SOURCE_SOFTWARE``, ``SOURCE_APP`` or ``SOURCE_API``.
        is_api: True when the sending was made by your own program through the API (``type`` is ``TYPE_API``).
    """

    TYPE_CAMPAIGN: ClassVar[str] = ENTRY_TYPE_CAMPAIGN
    TYPE_API: ClassVar[str] = ENTRY_TYPE_API
    SOURCE_SOFTWARE: ClassVar[str] = ENTRY_SOURCE_SOFTWARE
    SOURCE_APP: ClassVar[str] = ENTRY_SOURCE_APP
    SOURCE_API: ClassVar[str] = ENTRY_SOURCE_API

    sending_id: str = ""
    sent_on: datetime | None = None
    scheduled_date: datetime | None = None
    sender: str | None = None
    total_recipients: int = 0
    total_cost: float = 0.0
    campaign: str = ""
    sample_message: str = ""
    type: str | None = None
    source: str | None = None
    is_api: bool = False

    @classmethod
    def from_json(cls, data: object) -> HistoryEntry:
        f = Fields(data)
        return cls(
            sending_id=f.text("SendingId"),
            sent_on=f.instant("SentOn"),
            scheduled_date=f.instant("ScheduledDate"),
            sender=f.opt_text("Sender"),
            total_recipients=f.integer("TotalRecipients"),
            total_cost=f.number("TotalCost"),
            campaign=f.text("Campaign"),
            sample_message=f.text("SampleMessage"),
            type=f.opt_text("Type"),
            source=f.opt_text("Source"),
            is_api=f.flag("API"),
        )


@dataclass(frozen=True)
class HistoryResult:
    """Answer of ``GET /history``: the sendings of the period, and the period actually used by the API.

    Can be iterated and measured with ``len()``.

    Attributes:
        entries: The sendings.
        start_date: Start of the period actually used by the API.
        end_date: End of the period actually used by the API.
    """

    entries: tuple[HistoryEntry, ...] = ()
    start_date: datetime | None = None
    end_date: datetime | None = None

    @classmethod
    def from_json(cls, data: object) -> HistoryResult:
        f = Fields(data)
        query = Fields(f.get("query"))
        raw = f.get("data")
        # A list, or a single object when filtered on a sending ID
        items = [raw] if isinstance(raw, dict) else to_list(raw)
        return cls(
            entries=tuple(HistoryEntry.from_json(item) for item in items if isinstance(item, dict)),
            start_date=query.instant("x-startdate"),
            end_date=query.instant("x-enddate"),
        )

    def __iter__(self) -> Iterator[HistoryEntry]:
        return iter(self.entries)

    def __len__(self) -> int:
        return len(self.entries)


# --- Tools -------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class PhoneNumberInfo:
    """Analysis of a phone number (``GET /tools/msisdn``, https://api.oxisms.com/doc/#/tools/get_tools_msisdn).

    Only the format is checked: a valid number may not exist.

    Attributes:
        original_phone_number: The phone number as you gave it (e.g. ``"06.01.02.03.04"``).
        msisdn: The number in international MSISDN format (e.g. ``"33601020304"``).
        national_number: The number in national format (e.g. ``"0601020304"``).
        country_code: International dialing code of the country of the number (e.g. ``"33"``).
        country_iso: ISO code of the country of the number (e.g. ``"FR"``).
        is_valid: True if the format of the number is valid (its existence is not checked).
        is_mobile: True if the number is a mobile phone.
    """

    original_phone_number: str = ""
    msisdn: str | None = None
    national_number: str | None = None
    country_code: str | None = None
    country_iso: str | None = None
    is_valid: bool = False
    is_mobile: bool = False

    @classmethod
    def from_json(cls, data: object) -> PhoneNumberInfo:
        f = Fields(data)
        return cls(
            # The API sends "PhoneNumber" and "CountryIso" (documented as "OriginalPhoneNumber" and "CountryISO")
            original_phone_number=f.text("PhoneNumber", "OriginalPhoneNumber"),
            msisdn=f.opt_text("MSISDN"),
            national_number=f.opt_text("NationalNumber"),
            country_code=f.opt_text("CountryCode"),
            country_iso=f.opt_text("CountryISO"),
            is_valid=f.flag("IsValid"),
            is_mobile=f.flag("IsMobile"),
        )


@dataclass(frozen=True)
class ShortenedUrl:
    """A short URL (``GET /shortenurl``, https://api.oxisms.com/doc/#/send/get_shortenurl).

    Attributes:
        original_url: The URL you wanted to shorten.
        shortened_url: The short URL, with ``https://`` (e.g. ``"https://ssms.fr/l/2j5u6n"``).
        shortened_url_sms: The short URL to put in your message, without ``https://`` (e.g.
            ``"ssms.fr/l/2j5u6n"``): phones recognize it as a link and it saves 8 characters.
    """

    original_url: str = ""
    shortened_url: str = ""
    shortened_url_sms: str = ""

    @classmethod
    def from_json(cls, data: object) -> ShortenedUrl:
        f = Fields(data)
        return cls(
            original_url=f.text("OriginalUrl"),
            shortened_url=f.text("ShortenedUrl"),
            shortened_url_sms=f.text("ShortenedUrlSMS"),
        )
