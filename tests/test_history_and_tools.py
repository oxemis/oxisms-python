from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
import pytest

from oxisms import ENTRY_TYPE_API, HISTORY_TYPE_API, HistoryAPI, HistoryEntry, OxiSmsError

from fake_api import FakeApi, json_answer, no_content

CET = timezone(timedelta(hours=1))


def entry(sending_id: str) -> dict[str, Any]:
    return {
        "SendingId": sending_id,
        "SentOn": "2026-11-20T10:00:00+01:00",
        "ScheduledDate": None,
        "Sender": "ACME",
        "TotalRecipients": 10,
        "TotalCost": 10.5,
        "Campaign": "Promo",
        "SampleMessage": "Hi",
        "Type": "API",
        "Source": "API",
        "API": True,
    }


def test_history() -> None:
    api = FakeApi(
        json_answer(
            {
                "query": {"x-startdate": "2026-11-13T10:00:00+01:00", "x-enddate": "2026-11-20T10:00:00+01:00"},
                "data": [entry("s1"), entry("s2")],
            }
        )
    )
    result = api.client().history_api.get_history(
        datetime(2026, 11, 13, 10, tzinfo=CET), None, HistoryAPI.TYPE_API, HistoryAPI.SOURCE_API
    )
    api.assert_route("GET", "/history")
    assert api.query_items() == [("start", "2026-11-13T10:00:00+01:00"), ("type", "api"), ("source", "api")]
    assert len(result) == 2
    assert result.start_date == datetime(2026, 11, 13, 10, tzinfo=CET)
    assert result.end_date == datetime(2026, 11, 20, 10, tzinfo=CET)
    first = result.entries[0]
    assert first.type == HistoryEntry.TYPE_API == ENTRY_TYPE_API
    assert first.source == HistoryEntry.SOURCE_API
    assert first.is_api
    assert first.total_recipients == 10
    assert first.total_cost == 10.5
    assert first.sender == "ACME"
    assert first.sent_on == datetime(2026, 11, 20, 10, tzinfo=CET)
    assert [e.sending_id for e in result] == ["s1", "s2"]


def test_filters_are_lower_case() -> None:
    api = FakeApi(json_answer({"query": {}, "data": []}))
    api.client().history_api.get_history(type="Campaign", source="APP")
    assert api.query() == {"type": "campaign", "source": "app"}
    assert HISTORY_TYPE_API == "api"


def test_history_of_one_sending_is_a_single_object() -> None:
    # With sendingid, "data" is an object, not a list
    api = FakeApi(json_answer({"query": [], "data": entry("s1")}), no_content())
    client = api.client()
    sending = client.history_api.get_sending("s1")
    assert sending is not None and sending.sending_id == "s1"
    assert api.query() == {"sendingid": "s1"}
    assert client.history_api.get_sending("s2") is None


def test_one_sending_in_an_older_period() -> None:
    api = FakeApi(json_answer({"data": entry("s1")}))
    api.client().history_api.get_sending("s1", datetime(2026, 10, 1, tzinfo=CET), datetime(2026, 11, 30, tzinfo=CET))
    assert api.query_items() == [
        ("start", "2026-10-01T00:00:00+01:00"),
        ("end", "2026-11-30T00:00:00+01:00"),
        ("sendingid", "s1"),
    ]


def test_empty_history() -> None:
    api = FakeApi(json_answer({"query": [], "data": []}), no_content())
    client = api.client()
    assert len(client.history_api.get_history()) == 0
    assert len(client.history_api.get_history()) == 0
    assert api.query() == {}


@pytest.mark.parametrize(("type_", "source"), [("sms", None), (None, "web")])
def test_invalid_filter_is_refused(type_: str | None, source: str | None) -> None:
    api = FakeApi()
    with pytest.raises(OxiSmsError) as caught:
        api.client().history_api.get_history(None, None, type_, source)
    assert (caught.value.code, caught.value.reason) == (666, "INVALID_ARGUMENT")
    assert api.requests == []


def test_health_is_plain_text() -> None:
    api = FakeApi(
        httpx.Response(200, headers={"Content-Type": "text/html"}, content=b"OK\n"), httpx.Response(200, content=b"KO")
    )
    client = api.client()
    assert client.tools_api.is_api_healthy() is True
    api.assert_route("GET", "/health")
    assert client.tools_api.is_api_healthy() is False


def test_phone_numbers_info_follows_the_real_field_names() -> None:
    # The API sends "PhoneNumber" and "CountryIso" (documented as OriginalPhoneNumber and CountryISO)
    api = FakeApi(
        json_answer(
            [
                {
                    "PhoneNumber": "06.01.02.03.04",
                    "MSISDN": "33601020304",
                    "NationalNumber": "0601020304",
                    "CountryCode": 33,
                    "CountryIso": "FR",
                    "IsValid": True,
                    "IsMobile": True,
                },
                {
                    "PhoneNumber": "12",
                    "MSISDN": "",
                    "NationalNumber": "",
                    "CountryCode": None,
                    "CountryIso": None,
                    "IsValid": False,
                    "IsMobile": False,
                },
            ]
        )
    )
    infos = api.client().tools_api.get_phone_numbers_info(["06.01.02.03.04", "12"], "BE")
    api.assert_route("GET", "/tools/msisdn")
    assert api.query_items() == [("phonenumbers", "06.01.02.03.04;12"), ("countrycode", "BE")]
    assert infos[0].original_phone_number == "06.01.02.03.04"
    assert infos[0].msisdn == "33601020304"
    assert infos[0].national_number == "0601020304"
    assert infos[0].country_code == "33"
    assert infos[0].country_iso == "FR"
    assert infos[0].is_valid and infos[0].is_mobile
    assert not infos[1].is_valid
    assert infos[1].country_iso is None


def test_one_phone_number_info() -> None:
    api = FakeApi(
        json_answer(
            [{"OriginalPhoneNumber": "0601020304", "MSISDN": "33601020304", "CountryISO": "FR", "IsValid": True}]
        )
    )
    client = api.client()
    info = client.tools_api.get_phone_number_info("0601020304")
    assert api.query() == {"phonenumbers": "0601020304", "countrycode": "FR"}
    assert info is not None
    assert info.original_phone_number == "0601020304"
    assert info.country_iso == "FR"
    assert client.tools_api.get_phone_numbers_info([]) == []
    assert client.tools_api.get_phone_numbers_info(" ; ") == []
    assert len(api.requests) == 1


def test_shorten_url_is_an_object() -> None:
    answer = {
        "OriginalUrl": "https://example.com/a/very/long/url",
        "ShortenedUrl": "https://ssms.fr/l/2j5u6n",
        "ShortenedUrlSMS": "ssms.fr/l/2j5u6n",
    }
    api = FakeApi(json_answer(answer), json_answer([answer]))
    client = api.client()
    url = client.tools_api.shorten_url("https://example.com/a/very/long/url")
    api.assert_route("GET", "/shortenurl")
    assert api.query() == {"url": "https://example.com/a/very/long/url"}
    assert url.shortened_url == "https://ssms.fr/l/2j5u6n"
    assert url.shortened_url_sms == "ssms.fr/l/2j5u6n"
    assert url.original_url == "https://example.com/a/very/long/url"
    # As documented (a list): also read
    assert client.tools_api.shorten_url("https://example.com/a/very/long/url").shortened_url_sms == "ssms.fr/l/2j5u6n"
