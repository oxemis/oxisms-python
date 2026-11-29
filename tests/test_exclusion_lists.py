from __future__ import annotations

from datetime import datetime, timedelta, timezone

import httpx
import pytest

from oxisms import EXCLUSION_SOURCE_SMS, ExclusionEntry, OxiSmsError

from fake_api import FakeApi, json_answer, no_content


def test_unsubscribe_list_is_read_from_the_bare_list() -> None:
    api = FakeApi(
        json_answer([{"Id": 7, "PhoneNumber": "33600000001"}, {"Id": 9, "PhoneNumber": "33600000002"}]), no_content()
    )
    client = api.client()
    assert client.blacklists_api.get_blacklisted_phone_numbers(5) == {7: "33600000001", 9: "33600000002"}
    api.assert_route("GET", "/blacklist")
    assert api.query() == {"lastid": "5"}
    assert client.blacklists_api.get_blacklisted_phone_numbers() == {}
    assert api.query() == {"lastid": "-1"}


def test_an_envelope_is_also_read() -> None:
    api = FakeApi(json_answer({"query": {}, "data": [{"Id": 1, "PhoneNumber": "33600000001"}]}))
    assert api.client().blacklists_api.get_blacklisted_phone_numbers() == {1: "33600000001"}


def test_unsubscribe_list_with_details() -> None:
    api = FakeApi(
        json_answer(
            [
                {"Id": 7, "PhoneNumber": "33600000001", "DateAdded": "2026-11-16T10:00:00+01:00", "Source": "sms"},
                {"Id": 9, "PhoneNumber": "33600000002", "DateAdded": None, "Source": None},
            ],
            headers={"x-oxisms-details": "0"},
        )
    )
    entries = api.client().blacklists_api.get_blacklist_entries()
    assert api.query_items() == [("lastid", "-1"), ("details", "1")]
    assert len(entries) == 2
    assert entries.details_complete is False
    assert entries.last_id == 9
    first = entries.entries[0]
    assert first.source == ExclusionEntry.SOURCE_SMS == EXCLUSION_SOURCE_SMS
    assert first.date_added == datetime(2026, 11, 16, 10, tzinfo=timezone(timedelta(hours=1)))
    assert entries.entries[1].date_added is None
    assert [entry.phone_number for entry in entries] == ["33600000001", "33600000002"]


def test_entries_without_details_and_empty_list() -> None:
    api = FakeApi(json_answer([{"Id": 1, "PhoneNumber": "33600000001"}]), no_content())
    client = api.client()
    entries = client.bounces_api.get_bouncelist_entries(-1, False)
    assert api.query() == {"lastid": "-1"}
    assert entries.details_complete is None
    empty = client.bounces_api.get_bouncelist_entries()
    assert len(empty) == 0
    assert empty.details_complete is True
    assert empty.last_id is None


def test_add_sends_the_numbers_in_the_json_body() -> None:
    api = FakeApi(json_answer({"OK": ["33600000001", "33600000002"], "ERRORS": []}))
    assert api.client().blacklists_api.add_to_blacklist("+33600000001; +33600000002").is_success
    api.assert_route("POST", "/blacklist")
    assert api.request().url.query == b""
    assert api.request().headers["Content-Type"] == "application/json"
    assert api.body() == {"PhoneNumbers": ["+33600000001", "+33600000002"]}


def test_result_without_code_tells_which_numbers_were_refused() -> None:
    # {OK, ERRORS} in HTTP 200, without any "Code" field
    api = FakeApi(json_answer({"OK": ["33600000001"], "ERRORS": ["12"]}), json_answer({"OK": [], "ERRORS": ["12"]}))
    client = api.client()
    result = client.blacklists_api.add_to_blacklist(["+33600000001", "12"])
    assert api.body() == {"PhoneNumbers": ["+33600000001", "12"]}
    assert result.is_success is False
    assert result.ok == ("33600000001",)
    assert result.errors == {"12": ""}
    assert not client.blacklists_api.add_to_blacklist("12").is_success


def test_remove_from_unsubscribe_list() -> None:
    api = FakeApi(
        json_answer({"OK": ["33600000001"], "ERRORS": []}), json_answer({"OK": ["33600000001"], "ERRORS": []})
    )
    client = api.client()
    assert client.blacklists_api.remove_from_blacklist("+33600000001").ok == ("33600000001",)
    api.assert_route("DELETE", "/blacklist")
    assert api.body() == {"PhoneNumbers": ["+33600000001"]}
    assert api.request().url.query == b""
    assert client.blacklists_api.remove_from_blacklist(("+33600000001",)).is_success


@pytest.mark.parametrize("numbers", [" ; ", "", [], ["  "]])
def test_empty_list_is_refused_without_request(numbers: str | list[str]) -> None:
    api = FakeApi()
    with pytest.raises(OxiSmsError) as caught:
        api.client().blacklists_api.add_to_blacklist(numbers)
    assert (caught.value.code, caught.value.reason) == (666, "INVALID_ARGUMENT")
    assert api.requests == []


def test_bounce_list() -> None:
    answer = {"OK": ["33600000009"], "ERRORS": []}
    api = FakeApi(
        json_answer(
            [{"Id": 3, "PhoneNumber": "33600000009", "DateAdded": "2026-11-01T08:00:00+01:00", "Source": "detected"}],
            headers={"x-oxisms-details": "1"},
        ),
        json_answer([{"Id": 3, "PhoneNumber": "33600000009"}]),
        json_answer(answer),
        json_answer(answer),
    )
    client = api.client()
    entries = client.bounces_api.get_bouncelist_entries()
    api.assert_route("GET", "/bouncelist")
    assert entries.details_complete is True
    assert entries.entries[0].source == ExclusionEntry.SOURCE_DETECTED
    assert client.bounces_api.get_bounced_phone_numbers() == {3: "33600000009"}
    assert client.bounces_api.add_to_bouncelist(["+33600000009"]).ok == ("33600000009",)
    api.assert_route("POST", "/bouncelist")
    assert api.body() == {"PhoneNumbers": ["+33600000009"]}
    assert client.bounces_api.remove_from_bouncelist("+33600000009").is_success
    api.assert_route("DELETE", "/bouncelist")
    assert api.body() == {"PhoneNumbers": ["+33600000009"]}


def test_answer_without_content_means_success() -> None:
    api = FakeApi(httpx.Response(204))
    assert api.client().bounces_api.remove_from_bouncelist("+33600000009").is_success
