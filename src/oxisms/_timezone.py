"""Time zone of the API (Europe/Paris), without any extra dependency.

The tz database of the system is used when it exists (Linux, macOS). On a system without it (Windows
without the ``tzdata`` package), a built-in tzinfo applies the European rule in force since 1996: UTC+1,
UTC+2 from the last Sunday of March to the last Sunday of October (change at 01:00 UTC).
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, tzinfo

_ONE_HOUR = timedelta(hours=1)
_ZERO = timedelta(0)


def _last_sunday(year: int, month: int) -> date:
    """Last Sunday of March or October (both have 31 days)."""
    last = date(year, month, 31)
    return last - timedelta(days=(last.weekday() + 1) % 7)


class EuropeParis(tzinfo):
    """Europe/Paris with the rule in force since 1996 (fallback when the tz database is missing)."""

    def utcoffset(self, dt: datetime | None) -> timedelta:
        return _ONE_HOUR + self.dst(dt)

    def dst(self, dt: datetime | None) -> timedelta:
        if dt is None:
            return _ZERO
        local = dt.replace(tzinfo=None, fold=0)
        # Local time: summer time starts at 02:00 (CET) and ends at 03:00 (CEST); from 02:00 to 03:00 in
        # October, the hour is repeated: fold=0 is the first one (summer time), fold=1 the second one
        start = datetime.combine(_last_sunday(local.year, 3), time(2))
        end = datetime.combine(_last_sunday(local.year, 10), time(3))
        if end - _ONE_HOUR <= local < end and dt.fold == 1:
            return _ZERO
        return _ONE_HOUR if start <= local < end else _ZERO

    def tzname(self, dt: datetime | None) -> str:
        return "CEST" if self.dst(dt) else "CET"

    def fromutc(self, dt: datetime) -> datetime:
        utc = dt.replace(tzinfo=None)
        start = datetime.combine(_last_sunday(utc.year, 3), time(1))
        end = datetime.combine(_last_sunday(utc.year, 10), time(1))
        if start <= utc < end:
            return (utc + timedelta(hours=2)).replace(tzinfo=self)
        # The hour after the end of summer time is the second one of the repeated hour
        fold = 1 if end <= utc < end + _ONE_HOUR else 0
        return (utc + _ONE_HOUR).replace(tzinfo=self, fold=fold)

    def __repr__(self) -> str:
        return "EuropeParis()"


def _load_paris() -> tzinfo:
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo("Europe/Paris")
    except (ImportError, LookupError, OSError, ValueError):  # no tz database on this system
        return EuropeParis()


PARIS: tzinfo = _load_paris()
"""Time zone of the calendar days sent by the API (e.g. ``CreditsValidBefore``)."""


def paris_day(moment: datetime | date | None = None) -> date:
    """The day in Paris of an instant (now by default). A naive datetime is read as local time."""
    if moment is None:
        return datetime.now(PARIS).date()
    if not isinstance(moment, datetime):
        return moment
    return moment.astimezone(PARIS).date()
