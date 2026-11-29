"""The OxiSMS API client."""

from __future__ import annotations

from types import TracebackType

import httpx

from ._transport import DEFAULT_CONNECT_TIMEOUT, DEFAULT_MAX_RETRIES, DEFAULT_TIMEOUT, Transport
from .components import (
    BlacklistsAPI,
    BouncesAPI,
    HistoryAPI,
    SendAPI,
    SendersAPI,
    ToolsAPI,
    TrackingAPI,
    UserAPI,
)


class OxiSmsClient:
    """API client for OxiSMS (https://api.oxisms.com/doc/).

    Each feature of the API is reached through an attribute:

    - ``user_api``: your account (company name, credits, rates);
    - ``send_api``: send SMS now or later, compute their cost, list and cancel scheduled sendings;
    - ``senders_api``: your custom senders (list, add, remove);
    - ``tracking_api``: delivery status of your messages, replies of your recipients, statistics;
    - ``history_api``: the sendings made on your account;
    - ``blacklists_api``: your unsubscribe list (recipients who asked to receive no more SMS);
    - ``bounces_api``: your bounce list (invalid phone numbers);
    - ``tools_api``: phone number analysis, URL shortener, API health check.

    The client can be used as a context manager, which closes its HTTP connections at the end::

        with OxiSmsClient(login, password) as client:
            print(client.user_api.get_user().credits)

    Args:
        login: Your API login (create API keys in https://account.oxemis.com).
        password: Your API password.
        base_url: URL of the API (default ``"https://api.oxisms.com"``).
        timeout: Maximum duration of a request, in seconds (default 30).
        connect_timeout: Maximum duration to connect, in seconds (default 10).
        max_retries: Retries when the API answers "429 Too Many Requests", waiting for its ``Retry-After``
            header, up to 60 seconds (default 3, 0 to disable).
        user_agent: Text added at the end of the User-Agent header (e.g. ``"MyApp/2.0"``).
        transport: An httpx transport, e.g. ``httpx.MockTransport`` to simulate the API in your tests.
        http_client: Your own ``httpx.Client`` (proxies, certificates...). Its own settings apply: ``timeout``,
            ``connect_timeout`` and ``transport`` are then ignored, and the client is not closed by ``close()``.

    Raises:
        TypeError: If an option is invalid (a programming error, as in the JavaScript library).
    """

    def __init__(
        self,
        login: str,
        password: str,
        *,
        base_url: str | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        connect_timeout: float = DEFAULT_CONNECT_TIMEOUT,
        max_retries: int = DEFAULT_MAX_RETRIES,
        user_agent: str | None = None,
        transport: httpx.BaseTransport | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._transport = Transport(
            login,
            password,
            base_url=base_url,
            timeout=timeout,
            connect_timeout=connect_timeout,
            max_retries=max_retries,
            user_agent=user_agent,
            transport=transport,
            http_client=http_client,
        )
        self.user_api = UserAPI(self._transport)
        self.send_api = SendAPI(self._transport)
        self.senders_api = SendersAPI(self._transport)
        self.tracking_api = TrackingAPI(self._transport)
        self.history_api = HistoryAPI(self._transport)
        self.blacklists_api = BlacklistsAPI(self._transport)
        self.bounces_api = BouncesAPI(self._transport)
        self.tools_api = ToolsAPI(self._transport)

    @property
    def base_url(self) -> str:
        """URL of the API, without trailing slash (e.g. ``"https://api.oxisms.com"``)."""
        return self._transport.base_url

    @property
    def user_agent(self) -> str:
        """User-Agent sent with each request (e.g. ``"oxisms-python/1.0.0 (Python 3.10.22) MyApp/2.0"``)."""
        return self._transport.user_agent

    def close(self) -> None:
        """Close the HTTP connections (not those of an ``http_client`` you gave)."""
        self._transport.close()

    def __enter__(self) -> OxiSmsClient:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def __repr__(self) -> str:
        return f"OxiSmsClient(base_url={self.base_url!r})"
