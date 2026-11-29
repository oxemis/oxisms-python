from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest

from oxisms import FILTERED_UNSUBSCRIBED, REASON_INVALID_ARGUMENT, Message, OxiSmsError, Recipient, SendingRecipient

from fake_api import FakeApi, error_answer, json_answer, no_content


def send_answer() -> dict[str, Any]:
    return {
        "SendingId": "abc123",
        "TotalCost": 2,
        "Filtered": [
            {
                "PhoneNumber": "+33600000003",
                "MSISDN": "33600000003",
                "IsValidFormat": True,
                "IsMobile": True,
                "CountryCode": "33",
                "CountryISO": "FR",
                "FilteredReason": "Blacklist",
            },
        ],
        "Invalid": [
            {
                "PhoneNumber": "12",
                "MSISDN": "12",
                "IsValidFormat": False,
                "IsMobile": False,
                "CountryCode": None,
                "CountryISO": None,
            },
        ],
        "OK": [
            {
                "PhoneNumber": "+33600000001",
                "MSISDN": "33600000001",
                "IsValidFormat": True,
                "IsMobile": True,
                "CountryCode": "33",
                "CountryISO": "FR",
                "Encoding": "gsm",
                "Cost": 1,
                "TextMessage": "Hi Joe",
                "MetaData": {"Name": "Joe"},
                "Token": "tok1",
            },
            {
                "PhoneNumber": "+33600000002",
                "MSISDN": "33600000002",
                "IsValidFormat": True,
                "IsMobile": True,
                "CountryCode": "33",
                "CountryISO": "FR",
                "Encoding": "gsm",
                "Cost": 1,
                "TextMessage": "Hi",
                "Token": "tok2",
            },
        ],
    }


def test_send_posts_the_message_as_json() -> None:
    api = FakeApi(json_answer(send_answer()))
    message = (
        Message(text="Hi {{Name}}", campaign_name="Test", strategy=Message.STRATEGY_NOTIFICATION)
        .add_recipient(Recipient("+33600000001", {"Name": "Joe"}))
        .add_recipient("+33600000002")
    )
    sending = api.client().send_api.send(message)

    api.assert_route("POST", "/send")
    assert api.request().headers["Content-Type"] == "application/json"
    assert api.request().url.query == b""
    body = api.body()
    assert body["Message"] == {"Sender": None, "Text": "Hi {{Name}}"}
    assert body["Options"] == {
        "CampaignName": "Test",
        "Encoding": "auto",
        "Strategy": "notification",
        "Vocalization": False,
        "AllowDuplicates": False,
    }
    assert list(body) == ["Options", "Message", "Recipients"]

    assert sending.sending_id == "abc123"
    assert sending.total_cost == 2.0
    ok = sending.ok_recipients
    assert len(ok) == 2
    assert ok[0].token == "tok1"
    assert ok[0].text_message == "Hi Joe"
    assert ok[0].metadata == {"Name": "Joe"}
    assert ok[0].country_iso == "FR"
    assert ok[0].cost == 1.0
    assert ok[1].metadata is None
    assert sending.filtered_recipients[0].filtered_reason == SendingRecipient.FILTERED_UNSUBSCRIBED
    assert sending.filtered_recipients[0].filtered_reason == FILTERED_UNSUBSCRIBED
    assert sending.invalid_recipients[0].is_valid_format is False
    assert sending.invalid_recipients[0].country_code is None
    assert sending.credits is None
    assert sending.insufficient_credits is None


def test_metadata_is_given_to_its_own_recipient_only() -> None:
    message = Message(text="Hi").add_recipient("+33600000001", {"Name": "Joe"}).add_recipient("+33600000002")
    message.add_recipient(Recipient("+33600000003", {"Name": "Ann"}))
    message.add_recipient(Recipient("+33600000004"))
    assert message.to_dict()["Recipients"] == [
        {"PhoneNumber": "+33600000001", "MetaData": {"Name": "Joe"}},
        {"PhoneNumber": "+33600000002"},
        {"PhoneNumber": "+33600000003", "MetaData": {"Name": "Ann"}},
        {"PhoneNumber": "+33600000004"},
    ]


def test_metadata_of_the_payload_is_a_copy() -> None:
    metadata = {"Name": "Joe"}
    payload = Message(text="Hi").add_recipient("+33600000001", metadata).to_dict()
    payload["Recipients"][0]["MetaData"]["Name"] = "changed"
    assert metadata == {"Name": "Joe"}


def test_sender_reply_scheduled_date_and_max_credits() -> None:
    paris_winter = timezone(timedelta(hours=1))
    message = Message(
        text="Reply YES",
        sender="OxiSMS",
        allow_reply=True,
        scheduled_datetime=datetime(2026, 12, 1, 10, 0, 0, 123456, tzinfo=paris_winter),
        max_credits_per_sending=5,
        vocalization=True,
        allow_duplicates=True,
        encoding="UNICODE",
    ).add_recipient("+33600000001")
    payload = message.to_dict()
    assert payload["Message"] == {"Sender": "OxiSMS", "Text": "Reply YES", "AllowReply": True}
    assert payload["Options"] == {
        "ScheduledDateTime": "2026-12-01T10:00:00+01:00",
        "MaxCreditsPerSending": 5,
        "Encoding": "unicode",
        "Strategy": "commercial",
        "Vocalization": True,
        "AllowDuplicates": True,
    }
    # Without reply mode, the key is not sent
    assert "AllowReply" not in Message(text="x").to_dict()["Message"]


def test_naive_scheduled_date_is_local_time() -> None:
    naive = datetime(2026, 12, 1, 10, 0, 0)
    sent = Message(text="x", scheduled_datetime=naive).to_dict()["Options"]["ScheduledDateTime"]
    assert sent == naive.astimezone().isoformat(timespec="seconds")
    assert datetime.fromisoformat(sent).utcoffset() is not None


def test_encoding_and_strategy_are_checked() -> None:
    message = Message()
    message.encoding = "GSM"
    assert message.encoding == Message.ENCODING_GSM
    message.strategy = "Notification"
    assert message.strategy == "notification"
    with pytest.raises(OxiSmsError) as caught:
        message.encoding = "utf-8"
    assert (caught.value.code, caught.value.reason) == (666, REASON_INVALID_ARGUMENT)
    with pytest.raises(OxiSmsError) as caught:
        Message(strategy="marketing")
    assert (caught.value.code, caught.value.reason) == (666, "INVALID_ARGUMENT")
    with pytest.raises(TypeError):
        Message(encoding=None)  # type: ignore[arg-type]
    assert message.encoding == "gsm"


def test_message_without_text_does_not_fail() -> None:
    assert Message().text == ""
    assert Message().to_dict()["Message"] == {"Sender": None, "Text": ""}
    assert Recipient().phone_number == ""


def test_send_with_no_valid_recipient_left() -> None:
    # SendingId and OK are null when no valid recipient is left
    api = FakeApi(
        json_answer({"SendingId": None, "TotalCost": 0, "Filtered": [], "Invalid": [{"PhoneNumber": "12"}], "OK": None})
    )
    sending = api.client().send_api.send(Message(text="Hi").add_recipient("12"))
    assert sending.sending_id is None
    assert sending.ok_recipients == ()
    assert len(sending.invalid_recipients) == 1
    assert sending.invalid_recipients[0].phone_number == "12"


def test_send_json_accepts_a_string_or_a_dict() -> None:
    api = FakeApi(json_answer(send_answer()), json_answer(send_answer()))
    raw = '{"Message": {"Text": "Hi é"}, "Recipients": [{"PhoneNumber": "+33600000001"}]}'
    client = api.client()
    assert client.send_api.send_json(raw).sending_id == "abc123"
    assert api.request().content == raw.encode("utf-8")
    client.send_api.send_json({"Message": {"Text": "Hi 😀"}, "Recipients": []})
    assert api.body() == {"Message": {"Text": "Hi 😀"}, "Recipients": []}
    assert "😀".encode() in api.request().content  # UTF-8, not \\u escapes


def test_cost() -> None:
    api = FakeApi(
        json_answer(
            {
                "Credits": 1,
                "Filtered": [],
                "InsufficientCredits": True,
                "Invalid": [],
                "OK": [{"PhoneNumber": "+33600000001", "Cost": 2}],
                "TotalCost": 2,
            }
        )
    )
    message = Message(text="Hi", max_credits_per_sending=1).add_recipient("+33600000001")
    cost = api.client().send_api.get_cost_of_message(message)
    api.assert_route("POST", "/cost")
    assert "MaxCreditsPerSending" not in api.body()["Options"]
    assert message.max_credits_per_sending == 1
    assert cost.sending_id is None
    assert cost.total_cost == 2.0
    assert cost.credits == 1.0
    assert cost.insufficient_credits is True
    assert cost.ok_recipients[0].cost == 2.0


def test_cost_json() -> None:
    api = FakeApi(json_answer({"Credits": "10.5", "InsufficientCredits": "0", "TotalCost": "1.7"}))
    cost = api.client().send_api.get_cost_of_message_json(json.dumps({"Message": {"Text": "Hi"}}))
    api.assert_route("POST", "/cost")
    assert (cost.credits, cost.insufficient_credits, cost.total_cost) == (10.5, False, 1.7)


def test_merge_field_error() -> None:
    api = FakeApi(
        error_answer(
            400,
            "Unknown merge fields",
            Reason="UNKNOWN_MERGE_FIELDS",
            Details=[{"Field": "FirstName", "MissingFor": 1}],
        )
    )
    with pytest.raises(OxiSmsError) as caught:
        api.client().send_api.send(Message(text="Hi {{FirstName}}").add_recipient("+33600000001"))
    assert caught.value.reason == OxiSmsError.REASON_UNKNOWN_MERGE_FIELDS
    assert caught.value.details == [{"Field": "FirstName", "MissingFor": 1}]


def test_get_scheduled() -> None:
    api = FakeApi(
        json_answer(
            [
                {
                    "SendingId": "s1",
                    "ScheduledDateTime": "2026-12-01T10:00:00+01:00",
                    "NbSMS": 3,
                    "Cost": "4.5",
                    "Message": None,
                    "Campaign": "Promo",
                },
                {"SendingId": "s2", "ScheduledDateTime": None},
            ]
        ),
        no_content(),
    )
    client = api.client()
    scheduled = client.send_api.get_scheduled()
    api.assert_route("GET", "/scheduled")
    assert scheduled[0].sending_id == "s1"
    assert scheduled[0].scheduled_datetime == datetime(2026, 12, 1, 10, 0, tzinfo=timezone(timedelta(hours=1)))
    assert scheduled[0].scheduled_datetime is not None
    assert scheduled[0].scheduled_datetime.isoformat() == "2026-12-01T10:00:00+01:00"
    assert scheduled[1].scheduled_datetime is None
    assert scheduled[0].nb_sms == 3
    assert scheduled[0].cost == 4.5
    assert scheduled[0].message == ""
    assert scheduled[0].campaign == "Promo"
    assert client.send_api.get_scheduled() == []


def test_delete_scheduled() -> None:
    api = FakeApi(
        json_answer({"Code": 200, "Message": "OK"}),
        no_content(),
        error_answer(404, "SendingId not found"),
        json_answer({"Code": 500, "Message": "Not cancelled"}),
    )
    client = api.client()
    client.send_api.delete_scheduled("s1")  # returns None, raises on failure
    api.assert_route("DELETE", "/scheduled")
    assert api.query() == {"sendingid": "s1"}
    client.send_api.delete_scheduled("s1")
    with pytest.raises(OxiSmsError) as caught:
        client.send_api.delete_scheduled("unknown")
    assert caught.value.code == 404
    with pytest.raises(OxiSmsError) as caught:
        client.send_api.delete_scheduled("s2")
    assert (caught.value.code, caught.value.message, caught.value.http_status) == (500, "Not cancelled", 200)


def test_text_that_is_not_valid_utf8_is_refused_without_request() -> None:
    api = FakeApi()
    message = Message(text="\udcb1 lone surrogate").add_recipient("+33600000001")
    with pytest.raises(OxiSmsError) as caught:
        api.client().send_api.send(message)
    assert (caught.value.code, caught.value.reason) == (666, REASON_INVALID_ARGUMENT)
    assert not caught.value.is_network_error
    assert api.requests == []


def test_metadata_that_is_not_json_is_refused_without_request() -> None:
    api = FakeApi()
    message = Message(text="Hi {{When}}").add_recipient("+33600000001", {"When": datetime(2026, 1, 1)})
    with pytest.raises(OxiSmsError) as caught:
        api.client().send_api.send(message)
    assert (caught.value.code, caught.value.reason) == (666, REASON_INVALID_ARGUMENT)
    assert api.requests == []
