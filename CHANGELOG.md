# Changelog

All notable changes to this library are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-11-29

First version of the Python library, with the same coverage as the PHP library (`oxemis/oxisms` 1.1).
Python 3.10 or higher; `httpx` is the only dependency.

### Added

- `OxiSmsClient(login, password, *, base_url, timeout, connect_timeout, max_retries, user_agent, transport,
  http_client)`: standard HTTP Basic authentication, User-Agent `oxisms-python/1.0.0 (Python 3.x.y)` followed by
  the optional suffix, a single HTTP client shared by all the components, 30-second
  timeout by default, automatic retries on `429 Too Many Requests` honoring `Retry-After` (up to 60 seconds),
  `transport` to simulate the API in tests (`httpx.MockTransport`), usable as a context manager.
- Every documented route of the API, in one component per domain:
  - `user_api` (`/user`): `get_user()`, with `User.is_credits_valid_on()` and `User.get_rate_for_country_code()`;
  - `send_api` (`/send`, `/cost`, `/scheduled`): `send()`, `send_json()`, `get_cost_of_message()`,
    `get_cost_of_message_json()`, `get_scheduled()`, `delete_scheduled()`;
  - `senders_api` (`/senders`): `get_senders()`, `get_validated_senders()`, `get_pending_senders()`,
    `get_blocked_senders()`, `add_sender()`, `delete_sender()` (both return the `ListUpdateResult` of the API);
  - `tracking_api` (`/status`, `/status/list`, `/replies`, `/statistics`): status by sending, message (token) or
    recipient, status over a period with pagination (`get_status_page()`, which reads the `X-Next-After` header,
    and `get_status_for_period()`, which reads every page as you iterate), list of the status codes, replies by
    sending, message or period, statistics by sending or period;
  - `history_api` (`/history`): `get_history()` with the `type` and `source` filters, `get_sending()`;
  - `blacklists_api` (`/blacklist`) and `bounces_api` (`/bouncelist`): numbers indexed by their ID, entries with
    the date each number was added and its origin (`details=1`, completeness read from the `x-oxisms-details`
    header), additions and removals that return the accepted and refused numbers (`ListUpdateResult`);
  - `tools_api`: `is_api_healthy()` (`/health`), `get_phone_numbers_info()` and `get_phone_number_info()`
    (`/tools/msisdn`), `shorten_url()` (`/shortenurl`).
- `Message` (mutable dataclass with keyword arguments and a chainable `add_recipient()`) and `Recipient`; every
  answer is a frozen, typed dataclass (`User`, `Sending`, `SendingRecipient`, `MessageStatus`, `StatusPage`,
  `HistoryResult`, `StatisticsResult`...).
- `OxiSmsError`, the only exception for API, network and argument errors: `code`, `message`, `http_status`,
  `reason`, `details` (e.g. `UNKNOWN_MERGE_FIELDS` with the missing fields), `response_body`, `is_network_error`,
  original exception in `__cause__`. `reason` is the one of the API, or `INVALID_ARGUMENT` / `INVALID_RESPONSE`
  (code 666, `CODE_LIBRARY`) for an error detected by the library, None otherwise. Invalid arguments (encoding,
  strategy, history filter, missing criterion, empty list of numbers...) are refused before any request with code
  666 and `INVALID_ARGUMENT`; an invalid option of the client raises a `TypeError`.
- Actions without a useful result (`delete_scheduled()`) return None and raise an `OxiSmsError` when they fail;
  collections are always lists or dicts, empty when there is nothing; a single object that is absent is None.
- Constants for every value of the API (`ENCODING_*`, `STRATEGY_*`, `STATE_*`, `FILTERED_*`, `EXCLUSION_SOURCE_*`,
  `HISTORY_TYPE_*`, `HISTORY_SOURCE_*`, `REASON_*`, `CODE_LIBRARY`), also available on the classes
  (`Message.ENCODING_GSM`, `MessageStatus.STATE_DELIVERED`...).
- Type hints (`py.typed`, checked with `mypy --strict`), unit tests without network (pytest).

### Behavior of the API taken into account

These points follow the real behavior of the API, which sometimes differs from its documentation; the PHP library
1.0 got some of them wrong.

- Phone numbers added to or removed from the unsubscribe and bounce lists are sent in the JSON body
  (`{"PhoneNumbers": [...]}`), never in the URL: they are personal data and URLs end up in server logs.
- The lists are read from the bare JSON list sent by the API (not from a `data` field).
- Additions and removals answer `{"OK": [...], "ERRORS": ...}` in HTTP 200, without a `Code` field: they return
  that result (`is_success` is True only when nothing was refused), and a refused sender (`ERRORS` indexed by the sender) is an
  answer, not an exception.
- The meta data of a recipient is only given to that recipient (each recipient gets its own JSON object).
- `/send` with no valid recipient left (`SendingId` and `OK` are `null`): `sending_id` is an empty string and
  `ok_recipients` is empty.
- `/health` answers plain text, not JSON.
- `/tools/msisdn` sends `PhoneNumber` and `CountryIso` (documented as `OriginalPhoneNumber` and `CountryISO`):
  both spellings are read.
- `/shortenurl` sends one object (documented as a list): both are read.
- `/history` with a sending ID sends one object in `data` (documented as a list): both are read.
- `CreditsValidBefore` is the last day of validity, included: it is read as a calendar day (`date`), and
  `User.is_credits_valid_on()` compares days in Paris time.
- `Credits`, `Cost` and the other numbers are read whatever their JSON type (decimal credits sent as strings, with a
  comma or a dot); field names are compared without case and unknown fields are ignored.
- A valid but empty JSON answer (`[]`) is an answer, not an error; `204 No Content` gives an empty result.
- A text that can't be encoded as UTF-8 JSON is refused with an `OxiSmsError` (666, `INVALID_ARGUMENT`) before any
  request.
