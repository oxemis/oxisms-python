from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from oxisms import Rate, User
from oxisms._timezone import PARIS

from fake_api import FakeApi, json_answer


def test_get_user() -> None:
    api = FakeApi(
        json_answer(
            {
                "CompanyName": "ACME",
                "Credits": 1520,
                "CreditsValidBefore": "2026-12-31",
                "Rates": [
                    {"CountryCode": 33, "Country": "France", "Cost": 1},
                    {"CountryCode": "32", "Country": "Belgium", "Cost": 1.7},
                ],
                "SomethingNew": True,
            }
        )
    )
    user = api.client().user_api.get_user()
    api.assert_route("GET", "/user")
    assert isinstance(user, User)
    assert user.company_name == "ACME"
    assert user.credits == 1520.0
    assert user.credits_valid_before == date(2026, 12, 31)
    assert user.rates[0] == Rate(country="France", country_code="33", cost=1.0)
    assert user.rates[1] == Rate(country="Belgium", country_code="32", cost=1.7)
    assert user.get_rate_for_country_code(32) == 1.7
    assert user.get_rate_for_country_code("+33") == 1.0
    assert user.get_rate_for_country_code("1") is None


def test_credits_valid_before_is_the_last_day_included_in_paris_time() -> None:
    user = User.from_json({"CompanyName": "ACME", "Credits": 10, "CreditsValidBefore": "2026-12-31", "Rates": []})
    assert user.credits_valid_before == date(2026, 12, 31)
    assert user.is_credits_valid_on(datetime(2026, 12, 31, 23, 30, tzinfo=PARIS))
    assert not user.is_credits_valid_on(datetime(2027, 1, 1, 0, 10, tzinfo=PARIS))
    # 23:30 UTC on Dec 31 is already Jan 1 in Paris
    assert not user.is_credits_valid_on(datetime(2026, 12, 31, 23, 30, tzinfo=timezone.utc))
    assert user.is_credits_valid_on(datetime(2026, 12, 31, 21, 30, tzinfo=timezone(timedelta(hours=-1))))
    assert user.is_credits_valid_on(date(2026, 12, 31))
    assert not user.is_credits_valid_on(date(2027, 1, 1))


def test_null_and_unusual_values_do_not_fail() -> None:
    api = FakeApi(json_answer({"CompanyName": None, "Credits": "12,5", "CreditsValidBefore": None, "Rates": None}))
    user = api.client().user_api.get_user()
    assert user.company_name == ""
    assert user.credits == 12.5
    assert user.credits_valid_before is None
    assert user.is_credits_valid_on()
    assert user.rates == ()


def test_field_names_are_read_without_case() -> None:
    api = FakeApi(json_answer({"companyname": "ACME", "CREDITS": 3, "creditsvalidbefore": "2027-01-15"}))
    user = api.client().user_api.get_user()
    assert user.company_name == "ACME"
    assert user.credits == 3.0
    assert user.credits_valid_before == date(2027, 1, 15)


def test_answer_that_is_not_an_object() -> None:
    api = FakeApi(json_answer([]))
    assert api.client().user_api.get_user() == User()
