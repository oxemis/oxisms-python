"""A simulated OxiSMS API: answers are taken in order from a queue, no request leaves the machine."""

from __future__ import annotations

import json
from typing import Any

import httpx

from oxisms import OxiSmsClient

Answer = httpx.Response | Exception


class FakeApi:
    """Records the requests of an OxiSmsClient and answers them with ``answers``, in order."""

    def __init__(self, *answers: Answer) -> None:
        self.answers: list[Answer] = list(answers)
        self.requests: list[httpx.Request] = []

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if not self.answers:
            raise AssertionError(f"Unexpected request: {request.method} {request.url}")
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    def client(self, **options: Any) -> OxiSmsClient:
        return OxiSmsClient("my-login", "my-password", transport=httpx.MockTransport(self._handle), **options)

    def request(self, index: int = -1) -> httpx.Request:
        assert self.requests, "No request was sent."
        return self.requests[index]

    def query(self, index: int = -1) -> dict[str, str]:
        """Query parameters of a request, in their order."""
        return dict(self.request(index).url.params.multi_items())

    def query_items(self, index: int = -1) -> list[tuple[str, str]]:
        return list(self.request(index).url.params.multi_items())

    def body(self, index: int = -1) -> Any:
        """JSON body of a request."""
        return json.loads(self.request(index).content)

    def assert_route(self, method: str, path: str, index: int = -1) -> None:
        request = self.request(index)
        assert (request.method, request.url.path) == (method, path)


def json_answer(data: Any, status: int = 200, headers: dict[str, str] | None = None) -> httpx.Response:
    return httpx.Response(
        status,
        headers={"Content-Type": "application/json", **(headers or {})},
        content=json.dumps(data, ensure_ascii=False).encode("utf-8"),
    )


def no_content() -> httpx.Response:
    return httpx.Response(204)


def error_answer(code: int, message: str, **extra: Any) -> httpx.Response:
    """The error answer of the API: {"Code": ..., "Message": ..., "Reason"?: ..., "Details"?: ...}."""
    return json_answer({"Code": code, "Message": message, **extra}, code)
