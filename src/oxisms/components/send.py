"""Send SMS, now or later, compute their cost, list and cancel scheduled sendings."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .._convert import to_opt_int, to_str
from .._transport import ApiResponse
from ..errors import OxiSmsError
from ..message import Message
from ..objects import ScheduledSending, Sending
from ._base import Component


class SendAPI(Component):
    """Send SMS, now or later, compute their cost, list and cancel scheduled sendings.

    Reached with ``client.send_api``. API routes: https://api.oxisms.com/doc/#/send
    """

    def send(self, message: Message) -> Sending:
        """Send a message to its recipients (``POST /send``).

        Recipients of your unsubscribe and bounce lists, and those whose destination is not covered, are removed
        (``Sending.filtered_recipients``); invalid numbers too (``Sending.invalid_recipients``). If no valid
        recipient is left, nothing is sent and ``Sending.sending_id`` is None.

        Returns:
            The sending: its ID (to follow it with ``tracking_api``), total cost, and the OK / filtered / invalid
            recipients.

        Raises:
            OxiSmsError: The sending is refused, with the reason in the message: code 406 (not enough credits,
                ``max_credits_per_sending`` exceeded, forbidden content...), 403 (duplicates), 400 (invalid
                content; reason ``UNKNOWN_MERGE_FIELDS`` when merge fields are missing, see ``details``).
        """
        return self.send_json(message.to_dict())

    def send_json(self, message: str | Mapping[str, Any]) -> Sending:
        """Send a message given as JSON, a string or a dict (``POST /send``).

        See https://api.oxisms.com/doc/#/send/post_send for its format, and ``send()`` for the answer.
        """
        return Sending.from_json(self._post("/send", message).json())

    def get_cost_of_message(self, message: Message) -> Sending:
        """Compute the cost of a message without sending it (``POST /cost``). No credit is used.

        The cost is given even if it exceeds your credits: see ``Sending.insufficient_credits`` and
        ``Sending.credits``. The other checks of ``send()`` apply (duplicates, scheduled date, merge fields...).
        ``max_credits_per_sending`` is ignored here.

        Returns:
            Total cost, your credits, whether they are sufficient, and the recipients (no sending ID and no
            token: nothing is sent).
        """
        payload = message.to_dict()
        payload["Options"].pop("MaxCreditsPerSending", None)
        return self.get_cost_of_message_json(payload)

    def get_cost_of_message_json(self, message: str | Mapping[str, Any]) -> Sending:
        """Compute the cost of a message given as JSON, a string or a dict, without sending it (``POST /cost``).

        See https://api.oxisms.com/doc/#/send/post_cost.
        """
        return Sending.from_json(self._post("/cost", message).json())

    def get_scheduled(self) -> list[ScheduledSending]:
        """Your sendings scheduled for later (``GET /scheduled``). Empty if there is none."""
        result = self._transport.request("GET", "/scheduled").json()
        if not isinstance(result, list):
            return []
        return [ScheduledSending.from_json(item) for item in result if isinstance(item, dict)]

    def delete_scheduled(self, sending_id: str) -> None:
        """Cancel a scheduled sending (``DELETE /scheduled``). Its credits are given back.

        Args:
            sending_id: ID of the sending (``ScheduledSending.sending_id``).

        Raises:
            OxiSmsError: Code 404 if the sending is unknown or no longer scheduled, or if the API does not confirm
                the cancellation.
        """
        response = self._transport.request("DELETE", "/scheduled", {"sendingid": sending_id})
        result = response.json()
        code = to_opt_int(result.get("Code")) if isinstance(result, dict) else None
        if code is not None and code != 200:
            message = to_str(result.get("Message")) or f"The sending {sending_id} was not cancelled."
            raise OxiSmsError(message, code, http_status=response.status_code, response_body=response.text)

    def _post(self, route: str, message: str | Mapping[str, Any]) -> ApiResponse:
        if isinstance(message, str):
            return self._transport.request("POST", route, content=message)
        return self._transport.request("POST", route, json_body=dict(message))
