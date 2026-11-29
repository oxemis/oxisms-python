from __future__ import annotations

import base64
import platform
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

import httpx
import pytest

import oxisms
from oxisms import (
    BlacklistsAPI,
    BouncesAPI,
    HistoryAPI,
    OxiSmsClient,
    OxiSmsError,
    SendAPI,
    SendersAPI,
    ToolsAPI,
    TrackingAPI,
    UserAPI,
)

from fake_api import FakeApi, error_answer, json_answer


def test_every_component_is_reachable() -> None:
    with OxiSmsClient("login", "password") as client:
        assert isinstance(client.user_api, UserAPI)
        assert isinstance(client.send_api, SendAPI)
        assert isinstance(client.senders_api, SendersAPI)
        assert isinstance(client.tracking_api, TrackingAPI)
        assert isinstance(client.history_api, HistoryAPI)
        assert isinstance(client.blacklists_api, BlacklistsAPI)
        assert isinstance(client.bounces_api, BouncesAPI)
        assert isinstance(client.tools_api, ToolsAPI)
        assert client.base_url == "https://api.oxisms.com"
        assert client.user_agent == f"oxisms-python/1.0.0 (Python {platform.python_version()})"
    assert oxisms.__version__ == "1.0.0"


def test_components_share_one_http_client() -> None:
    client = OxiSmsClient("login", "password")
    transports = {id(getattr(client, name)._transport) for name in vars(client) if name.endswith("_api")}
    assert len(transports) == 1


def test_standard_basic_authentication_and_headers() -> None:
    api = FakeApi(json_answer({"CompanyName": "ACME"}))
    api.client(user_agent="MyApp/2.0").user_api.get_user()
    request = api.request()
    assert request.headers["Authorization"] == "Basic " + base64.b64encode(b"my-login:my-password").decode()
    assert request.headers["User-Agent"] == f"oxisms-python/1.0.0 (Python {platform.python_version()}) MyApp/2.0"
    assert request.headers["Accept"] == "application/json"
    assert request.url.host == "api.oxisms.com"
    assert "Content-Type" not in request.headers


def test_base_url_option() -> None:
    api = FakeApi(json_answer({"CompanyName": "ACME"}))
    client = api.client(base_url="http://localhost:8080/")
    client.user_api.get_user()
    assert str(api.request().url) == "http://localhost:8080/user"
    assert client.base_url == "http://localhost:8080"


def test_base_url_none_is_the_default() -> None:
    assert OxiSmsClient("login", "password", base_url=None).base_url == "https://api.oxisms.com"


@pytest.mark.parametrize(
    "options",
    [{"base_url": ""}, {"max_retries": -1}, {"max_retries": True}, {"timeout": 0}, {"connect_timeout": -1.0}],
)
def test_invalid_options_are_refused(options: dict[str, object]) -> None:
    with pytest.raises(TypeError):
        OxiSmsClient("login", "password", **options)  # type: ignore[arg-type]


def test_transport_and_http_client_are_exclusive() -> None:
    with pytest.raises(TypeError), httpx.Client() as http:
        mock = httpx.MockTransport(lambda request: httpx.Response(200))
        OxiSmsClient("login", "password", transport=mock, http_client=http)


def test_own_http_client_is_used_and_not_closed() -> None:
    api = FakeApi(json_answer({"CompanyName": "ACME"}))
    http = httpx.Client(transport=httpx.MockTransport(api._handle))
    with OxiSmsClient("login", "password", http_client=http) as client:
        assert client.user_api.get_user().company_name == "ACME"
    assert not http.is_closed
    assert api.request().headers["Authorization"].startswith("Basic ")
    http.close()


def test_retries_on_429_with_retry_after(monkeypatch: pytest.MonkeyPatch) -> None:
    waits: list[float] = []
    monkeypatch.setattr("oxisms._transport.time.sleep", waits.append)
    api = FakeApi(
        httpx.Response(429, headers={"Retry-After": "0"}),
        httpx.Response(429, headers={"Retry-After": "2"}),
        httpx.Response(429),
        json_answer({"CompanyName": "ACME"}),
    )
    assert api.client().user_api.get_user().company_name == "ACME"
    assert len(api.requests) == 4
    assert waits == [2.0, 1.0]  # no wait for "0", 1 second without header


def test_retry_after_as_an_http_date(monkeypatch: pytest.MonkeyPatch) -> None:
    waits: list[float] = []
    monkeypatch.setattr("oxisms._transport.time.sleep", waits.append)
    soon = format_datetime(datetime.now(timezone.utc) + timedelta(seconds=30), usegmt=True)
    past = format_datetime(datetime.now(timezone.utc) - timedelta(seconds=30), usegmt=True)
    api = FakeApi(
        httpx.Response(429, headers={"Retry-After": soon}),
        httpx.Response(429, headers={"Retry-After": past}),
        json_answer({"CompanyName": "ACME"}),
    )
    api.client().user_api.get_user()
    assert len(waits) == 1 and 25 <= waits[0] <= 30


def test_gives_up_after_max_retries() -> None:
    api = FakeApi(httpx.Response(429, headers={"Retry-After": "0"}), error_answer(429, "Too many requests"))
    with pytest.raises(OxiSmsError) as caught:
        api.client(max_retries=1).user_api.get_user()
    assert caught.value.code == 429
    assert caught.value.http_status == 429
    assert caught.value.message == "Too many requests"
    assert caught.value.reason is None
    assert len(api.requests) == 2


def test_no_retry_when_disabled() -> None:
    api = FakeApi(httpx.Response(429, headers={"Retry-After": "0"}))
    with pytest.raises(OxiSmsError):
        api.client(max_retries=0).user_api.get_user()
    assert len(api.requests) == 1


def test_does_not_wait_for_a_too_long_retry_after() -> None:
    api = FakeApi(httpx.Response(429, headers={"Retry-After": "3600"}))
    with pytest.raises(OxiSmsError) as caught:
        api.client().user_api.get_user()
    assert caught.value.code == 429
    assert caught.value.reason is None
    assert len(api.requests) == 1


@pytest.mark.parametrize(
    "error",
    [httpx.ConnectError("Could not resolve host"), httpx.ReadTimeout("Timed out"), httpx.RemoteProtocolError("Bad")],
)
def test_network_error_becomes_oxisms_error(error: Exception) -> None:
    api = FakeApi(error)
    with pytest.raises(OxiSmsError) as caught:
        api.client().user_api.get_user()
    e = caught.value
    assert e.code == 0
    assert e.is_network_error
    assert e.__cause__ is error
    assert e.http_status is None
    assert e.response_body is None
    assert e.reason is None
    assert "Network error" in str(e)


def test_api_error_keeps_code_message_reason_and_details() -> None:
    api = FakeApi(
        error_answer(
            400,
            "Unknown merge fields",
            Reason="UNKNOWN_MERGE_FIELDS",
            Details=[{"Field": "FirstName", "MissingFor": 2}],
        )
    )
    with pytest.raises(OxiSmsError) as caught:
        api.client().send_api.send_json("{}")
    e = caught.value
    assert e.code == 400
    assert e.message == "Unknown merge fields" == str(e)
    assert e.reason == OxiSmsError.REASON_UNKNOWN_MERGE_FIELDS == oxisms.REASON_UNKNOWN_MERGE_FIELDS
    assert e.details == [{"Field": "FirstName", "MissingFor": 2}]
    assert e.http_status == 400
    assert e.response_body is not None and "UNKNOWN_MERGE_FIELDS" in e.response_body
    assert not e.is_network_error
    assert e.__cause__ is None


def test_code_of_the_body_is_kept() -> None:
    # The API may send a "Code" that differs from the HTTP status: like the PHP library, "code" is the API code
    api = FakeApi(json_answer({"Code": "406", "Message": "Not enough credits"}, 403))
    with pytest.raises(OxiSmsError) as caught:
        api.client().user_api.get_user()
    assert (caught.value.code, caught.value.http_status) == (406, 403)


def test_error_without_json_body() -> None:
    api = FakeApi(httpx.Response(502, content=b"<html>Bad gateway</html>"))
    with pytest.raises(OxiSmsError) as caught:
        api.client().user_api.get_user()
    assert caught.value.code == 502
    assert caught.value.message == "502 Bad Gateway"
    assert caught.value.reason is None and caught.value.details is None
    assert caught.value.response_body == "<html>Bad gateway</html>"


def test_invalid_json_answer_has_code_666() -> None:
    api = FakeApi(httpx.Response(200, content=b"not json"))
    with pytest.raises(OxiSmsError) as caught:
        api.client().user_api.get_user()
    assert caught.value.code == oxisms.CODE_LIBRARY == OxiSmsError.CODE_LIBRARY == 666
    assert caught.value.reason == oxisms.REASON_INVALID_RESPONSE == "INVALID_RESPONSE"
    assert caught.value.http_status == 200
    assert caught.value.response_body == "not json"
    assert isinstance(caught.value.__cause__, ValueError)


def test_empty_json_list_is_an_answer_not_an_error() -> None:
    api = FakeApi(json_answer([]))
    assert api.client().blacklists_api.get_blacklisted_phone_numbers() == {}


def test_error_is_picklable_and_readable() -> None:
    import pickle

    error = OxiSmsError("Boom", 400, http_status=400, reason="R", details=[1], response_body="{}")
    copy = pickle.loads(pickle.dumps(error))
    assert (copy.message, copy.code, copy.reason, copy.details) == ("Boom", 400, "R", [1])
    assert "Boom" in repr(error)
