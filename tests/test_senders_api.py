from __future__ import annotations

from fake_api import FakeApi, json_answer, no_content


def test_get_senders() -> None:
    answer = {"OK": ["ACME", "Promo"], "PENDING": ["NewOne"], "BLOCKED": ["Bank"]}
    api = FakeApi(*(json_answer(answer) for _ in range(4)))
    client = api.client()
    senders = client.senders_api.get_senders()
    api.assert_route("GET", "/senders")
    assert senders.validated == ("ACME", "Promo")
    assert senders.pending == ("NewOne",)
    assert senders.blocked == ("Bank",)
    assert senders.is_validated("acme")
    assert not senders.is_validated("NewOne")
    assert client.senders_api.get_validated_senders() == ["ACME", "Promo"]
    assert client.senders_api.get_pending_senders() == ["NewOne"]
    assert client.senders_api.get_blocked_senders() == ["Bank"]


def test_empty_senders() -> None:
    api = FakeApi(json_answer({"OK": [], "PENDING": [], "BLOCKED": []}))
    senders = api.client().senders_api.get_senders()
    assert (senders.validated, senders.pending, senders.blocked) == ((), (), ())


def test_add_sender() -> None:
    api = FakeApi(json_answer({"OK": ["ACME"], "ERRORS": []}))
    result = api.client().senders_api.add_sender("ACME")
    assert result.is_success and result.ok == ("ACME",)
    api.assert_route("POST", "/senders")
    assert api.query() == {"sender": "ACME"}


def test_refused_sender_is_an_answer_not_an_exception() -> None:
    # HTTP 200 with ERRORS as an object indexed by the sender
    reason = "Invalid sender: must be alphanumeric, no spaces, and 11 characters max."
    answer = {"OK": [], "ERRORS": {"My Sender": reason}}
    api = FakeApi(json_answer(answer), json_answer(answer))
    client = api.client()
    result = client.senders_api.add_sender("My Sender")
    assert not result.is_success
    assert not client.senders_api.add_sender("My Sender").is_success
    assert result.errors == {"My Sender": reason}


def test_delete_sender() -> None:
    api = FakeApi(no_content(), json_answer({"OK": ["ACME"], "ERRORS": []}))
    client = api.client()
    assert client.senders_api.delete_sender("ACME").is_success  # 204: nothing refused
    api.assert_route("DELETE", "/senders")
    assert api.query() == {"sender": "ACME"}
    assert client.senders_api.delete_sender("ACME").ok == ("ACME",)
