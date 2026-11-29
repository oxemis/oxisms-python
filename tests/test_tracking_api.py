from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import pytest

from oxisms import STATE_FAILED, MessageStatus, OxiSmsError, StatisticsTotals, TrackingAPI

from fake_api import FakeApi, json_answer, no_content

CET = timezone(timedelta(hours=1))


def status_item(token: str, state: str = "delivered") -> dict[str, Any]:
    return {
        "SendingId": "s1",
        "Token": token,
        "Sender": None,
        "Recipient": "33600000001",
        "Message": "Hi",
        "StatusCode": "0",
        "StatusDesc": "Message received",
        "StatusDescFr": "Message reçu",
        "StatusState": state,
        "StatusUpdatedOn": "2026-11-20T10:00:05+01:00",
        "SentOn": "2026-11-20T10:00:00+01:00",
        "ScheduledDate": None,
    }


def test_status_by_sending_token_and_recipient() -> None:
    api = FakeApi(
        json_answer([status_item("t1"), status_item("t2", "failed")]),
        json_answer([status_item("t1")]),
        no_content(),
        json_answer([status_item("t1")]),
    )
    client = api.client()

    statuses = client.tracking_api.get_status_by_sending_id("s1")
    api.assert_route("GET", "/status")
    assert api.query() == {"sendingid": "s1"}
    assert len(statuses) == 2
    assert statuses[0].is_delivered
    assert statuses[0].status_code == 0
    assert statuses[0].status_desc_fr == "Message reçu"
    assert statuses[0].sent_on == datetime(2026, 11, 20, 10, tzinfo=CET)
    assert statuses[0].scheduled_date is None
    assert statuses[0].sender is None
    assert statuses[1].status_state == MessageStatus.STATE_FAILED == STATE_FAILED
    assert statuses[1].is_failed and not statuses[1].is_pending

    status = client.tracking_api.get_status_by_token("t1")
    assert status is not None and status.token == "t1"
    assert api.query() == {"token": "t1"}
    assert client.tracking_api.get_status_by_token("unknown") is None

    assert len(client.tracking_api.get_status_by_recipient("33600000001")) == 1
    assert api.query() == {"recipient": "33600000001"}


def test_status_state_defaults_to_unknown() -> None:
    assert MessageStatus.from_json({}).status_state == MessageStatus.STATE_UNKNOWN
    assert MessageStatus.from_json({"StatusState": None}).status_state == "unknown"


def test_status_without_criterion_is_refused_without_request() -> None:
    api = FakeApi()
    with pytest.raises(OxiSmsError) as caught:
        api.client().tracking_api.get_status(" ")
    assert (caught.value.code, caught.value.reason) == (666, OxiSmsError.REASON_INVALID_ARGUMENT)
    assert api.requests == []


def test_status_over_a_period_reads_every_page() -> None:
    api = FakeApi(
        json_answer([status_item("t1"), status_item("t2")], headers={"X-Next-After": "1234"}),
        json_answer([status_item("t3")]),
    )
    start = datetime(2026, 11, 1, tzinfo=CET)
    end = datetime(2026, 12, 1, tzinfo=CET)
    tokens = [status.token for status in api.client().tracking_api.get_status_for_period(start, end, 2)]
    assert tokens == ["t1", "t2", "t3"]
    assert api.query_items(0) == [
        ("start", "2026-11-01T00:00:00+01:00"),
        ("end", "2026-12-01T00:00:00+01:00"),
        ("limit", "2"),
    ]
    assert api.query_items(1) == [
        ("start", "2026-11-01T00:00:00+01:00"),
        ("end", "2026-12-01T00:00:00+01:00"),
        ("after", "1234"),
        ("limit", "2"),
    ]


def test_pages_are_requested_as_you_iterate() -> None:
    api = FakeApi(json_answer([status_item("t1")], headers={"X-Next-After": "5"}), json_answer([status_item("t2")]))
    iterator = api.client().tracking_api.get_status_for_period(
        datetime(2026, 11, 1, tzinfo=CET), datetime(2026, 11, 2, tzinfo=CET)
    )
    assert api.requests == []
    assert next(iterator).token == "t1"
    assert len(api.requests) == 1


def test_status_page() -> None:
    api = FakeApi(
        json_answer([status_item("t1")], headers={"X-Next-After": "99"}),
        no_content(),
        json_answer([], headers={"X-Next-After": "abc"}),
    )
    client = api.client()
    page = client.tracking_api.get_status_page(datetime(2026, 11, 1, tzinfo=CET), datetime(2026, 11, 2, tzinfo=CET))
    assert page.has_more
    assert page.next_after == 99
    assert len(page) == 1
    assert [status.token for status in page] == ["t1"]
    last = client.tracking_api.get_status_page(datetime(2026, 11, 1, tzinfo=CET), datetime(2026, 11, 2, tzinfo=CET), 99)
    assert api.query()["after"] == "99"
    assert not last.has_more
    assert last.statuses == ()
    odd = client.tracking_api.get_status_page(datetime(2026, 11, 1, tzinfo=CET), datetime(2026, 11, 2, tzinfo=CET))
    assert odd.next_after is None
    assert TrackingAPI.STATUS_PAGE_MAX == 10000 and TrackingAPI.PERIOD_MAX_DAYS == 31


def test_status_list() -> None:
    api = FakeApi(
        json_answer(
            [
                {
                    "StatusCode": 0,
                    "StatusDesc": "Message received",
                    "StatusDescDetail": "Received on the phone.",
                    "StatusDescFr": "Message reçu",
                    "StatusDescDetailFr": "Reçu sur le mobile.",
                }
            ]
        )
    )
    definitions = api.client().tracking_api.get_status_list()
    api.assert_route("GET", "/status/list")
    assert definitions[0].status_code == 0
    assert definitions[0].status_desc_detail == "Received on the phone."
    assert definitions[0].status_desc_detail_fr == "Reçu sur le mobile."


def test_replies() -> None:
    reply = {
        "SendingId": "s1",
        "Token": "t1",
        "From": "33600000001",
        "Message": "YES",
        "ReceivedOn": "2026-11-20T11:00:00+01:00",
    }
    api = FakeApi(json_answer([reply]), json_answer([reply]), json_answer([reply]), no_content())
    client = api.client()

    replies = client.tracking_api.get_replies_for_sending("s1")
    api.assert_route("GET", "/replies")
    assert api.query() == {"sendingid": "s1"}
    assert replies[0].message == "YES"
    assert replies[0].from_ == "33600000001"
    assert replies[0].received_on == datetime(2026, 11, 20, 11, tzinfo=CET)

    client.tracking_api.get_replies_for_message("t1")
    assert api.query() == {"token": "t1"}

    client.tracking_api.get_replies_for_period(datetime(2026, 11, 1, tzinfo=CET), datetime(2026, 11, 8, tzinfo=CET))
    assert api.query_items() == [("start", "2026-11-01T00:00:00+01:00"), ("end", "2026-11-08T00:00:00+01:00")]

    assert client.tracking_api.get_replies_for_sending("s2") == []


def test_replies_need_both_dates_and_a_criterion() -> None:
    api = FakeApi()
    client = api.client()
    with pytest.raises(OxiSmsError) as caught:
        client.tracking_api.get_replies(start=datetime.now(CET))
    assert (caught.value.code, caught.value.reason) == (666, "INVALID_ARGUMENT")
    with pytest.raises(OxiSmsError):
        client.tracking_api.get_replies()
    assert api.requests == []


def test_statistics() -> None:
    stats = {
        "SendingId": "s1",
        "CampaignId": "c1",
        "NbMessages": 10,
        "NbDelivered": 7,
        "NbFailed": 1,
        "NbPending": 2,
        "NbScheduled": 0,
        "NbCancelled": 0,
        "TotalCost": 10.5,
        "FirstSentOn": "2026-11-20T10:00:00+01:00",
        "LastStatusOn": None,
    }
    api = FakeApi(
        json_answer({"query": [], "data": [stats], "SendingIdsNotFound": "s9"}),
        json_answer(
            {
                "query": {"x-startdate": "2026-11-01T00:00:00+01:00", "x-enddate": "2026-12-01T00:00:00+01:00"},
                "data": [stats, stats],
                "SendingIdsNotFound": "",
            }
        ),
        no_content(),
    )
    client = api.client()

    result = client.tracking_api.get_statistics(["s1", "s9"])
    api.assert_route("GET", "/statistics")
    assert api.query() == {"sendingid": "s1,s9"}
    assert len(result) == 1
    assert result.sending_ids_not_found == ("s9",)
    sending = result.sendings[0]
    assert sending.campaign_id == "c1"
    assert sending.nb_delivered == 7
    assert sending.total_cost == 10.5
    assert sending.first_sent_on == datetime(2026, 11, 20, 10, tzinfo=CET)
    assert sending.last_status_on is None
    assert result.start_date is None

    period = client.tracking_api.get_statistics_for_period(datetime(2026, 11, 1, tzinfo=CET))
    assert api.query() == {"start": "2026-11-01T00:00:00+01:00"}
    assert period.end_date == datetime(2026, 12, 1, tzinfo=CET)
    assert period.sending_ids_not_found == ()
    assert period.totals == StatisticsTotals(
        nb_messages=20, nb_delivered=14, nb_failed=2, nb_pending=4, total_cost=21.0
    )
    assert [s.sending_id for s in period] == ["s1", "s1"]

    assert len(client.tracking_api.get_statistics_for_period(None, datetime.now(CET))) == 0


def test_statistics_ids_given_as_a_string() -> None:
    api = FakeApi(json_answer({"data": [], "SendingIdsNotFound": ["s1", " s2 "]}))
    result = api.client().tracking_api.get_statistics(" s1, s2 ,")
    assert api.query() == {"sendingid": "s1,s2"}
    assert result.sending_ids_not_found == ("s1", "s2")


def test_statistics_need_an_id_or_a_date() -> None:
    api = FakeApi()
    client = api.client()
    with pytest.raises(OxiSmsError):
        client.tracking_api.get_statistics(" , ")
    with pytest.raises(OxiSmsError):
        client.tracking_api.get_statistics_for_period()
    assert api.requests == []
