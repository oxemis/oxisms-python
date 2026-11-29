from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest

from oxisms._convert import (
    Fields,
    split_list,
    to_bool,
    to_datetime,
    to_day,
    to_float,
    to_int,
    to_opt_bool,
    to_opt_float,
    to_opt_int,
    to_str,
)
from oxisms._timezone import PARIS, EuropeParis, paris_day


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2026-11-20T10:00:00+01:00", datetime(2026, 11, 20, 10, tzinfo=timezone(timedelta(hours=1)))),
        ("2026-11-20T09:00:00Z", datetime(2026, 11, 20, 9, tzinfo=timezone.utc)),
        ("2026-11-20T10:00:00.5+0100", datetime(2026, 11, 20, 10, 0, 0, 500000, tzinfo=timezone(timedelta(hours=1)))),
        (
            "2026-11-20T10:00:00.1234567-05:30",
            datetime(2026, 11, 20, 10, 0, 0, 123456, tzinfo=timezone(-timedelta(hours=5, minutes=30))),
        ),
    ],
)
def test_instants_keep_their_offset(value: str, expected: datetime) -> None:
    result = to_datetime(value)
    assert result == expected
    assert result is not None and result.utcoffset() == expected.utcoffset()


def test_instant_without_offset_is_paris_time() -> None:
    winter = to_datetime("2026-11-20 10:00:00")
    summer = to_datetime("2026-07-14T10:00")
    assert winter is not None and winter.utcoffset() == timedelta(hours=1)
    assert summer is not None and summer.utcoffset() == timedelta(hours=2)


@pytest.mark.parametrize(
    "value", [None, "", "  ", "0000-00-00 00:00:00", "yesterday", "2026-13-40", 12, "2026-11-20T25:00"]
)
def test_unreadable_instants_are_none(value: object) -> None:
    assert to_datetime(value) is None


def test_days() -> None:
    assert to_day("2026-12-31") == date(2026, 12, 31)
    assert to_day("2026-12-31T23:30:00Z") == date(2027, 1, 1)  # its day in Paris
    assert to_day("2026-12-31 10:00") == date(2026, 12, 31)
    assert to_day("0000-00-00") is None
    assert to_day("2026-02-30") is None
    assert to_day(None) is None


def test_numbers_and_booleans() -> None:
    assert to_float("12,5") == 12.5
    assert to_float(" 4.5 ") == 4.5
    assert to_opt_float("abc") is None
    assert to_opt_float("nan") is None
    assert to_opt_float(float("inf")) is None
    assert to_float(None, 3.0) == 3.0
    assert to_int("12.9") == 12
    assert to_int("-3") == -3
    assert to_opt_int(9007199254740993) == 9007199254740993
    assert to_opt_int("1e400") is None
    assert to_bool("yes") and to_bool(1) and not to_bool("0") and not to_bool("")
    assert to_opt_bool("maybe") is None
    assert to_str(33) == "33" and to_str(1.0) == "1" and to_str(1.7) == "1.7" and to_str(None) == ""


def test_fields_ignore_case_and_unknown_fields() -> None:
    fields = Fields({"SendingId": "s1", "TOTALCOST": "2", "Other": {"x": 1}, 3: "ignored"})
    assert fields.text("sendingid") == "s1"
    assert fields.number("TotalCost") == 2.0
    assert fields.mapping("other") == {"x": 1}
    assert fields.get("Missing", "SendingId") == "s1"
    assert Fields(["not", "an", "object"]).text("x") == ""


def test_split_list() -> None:
    assert split_list(" a ; ;b;", ";") == ["a", "b"]
    assert split_list(["a ", "", " "], ";") == ["a"]


def test_paris_time_zone() -> None:
    assert paris_day(datetime(2026, 12, 31, 23, 30, tzinfo=timezone.utc)) == date(2027, 1, 1)
    assert paris_day(date(2026, 5, 1)) == date(2026, 5, 1)
    assert isinstance(paris_day(), date)
    assert datetime(2026, 7, 1, 12, tzinfo=PARIS).utcoffset() == timedelta(hours=2)


@pytest.mark.parametrize(
    ("utc", "offset"),
    [
        (datetime(2026, 3, 29, 0, 59), 1),
        (datetime(2026, 3, 29, 1, 0), 2),
        (datetime(2026, 10, 25, 0, 59), 2),
        (datetime(2026, 10, 25, 1, 0), 1),
        (datetime(2026, 1, 15, 12), 1),
        (datetime(2026, 8, 15, 12), 2),
    ],
)
def test_built_in_paris_rule_matches_the_tz_database(utc: datetime, offset: int) -> None:
    fallback = EuropeParis()
    local = utc.replace(tzinfo=timezone.utc).astimezone(fallback)
    assert local.utcoffset() == timedelta(hours=offset)
    assert local.replace(tzinfo=None) == utc + timedelta(hours=offset)
    reference = utc.replace(tzinfo=timezone.utc).astimezone(PARIS)
    assert local.replace(tzinfo=None) == reference.replace(tzinfo=None)
    assert local.fold == reference.fold
    # A local time read with the built-in rule gives the same instant as with the tz database (fold included)
    naive = local.replace(tzinfo=None)
    assert naive.replace(tzinfo=fallback).utcoffset() == naive.replace(tzinfo=PARIS).utcoffset()
    assert local.astimezone(timezone.utc).replace(tzinfo=None) == utc
