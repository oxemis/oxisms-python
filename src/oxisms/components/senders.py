"""Your custom senders."""

from __future__ import annotations

from ..objects import ListUpdateResult, Senders
from ._base import Component


class SendersAPI(Component):
    """Your custom senders (the name displayed instead of a short code, see ``Message.sender``).

    An alphanumeric sender must be added here, then validated by our team, before it can be used: until then it
    stays "pending". Reached with ``client.senders_api``. API routes: https://api.oxisms.com/doc/#/senders
    """

    def get_senders(self) -> Senders:
        """All your senders, by status: validated, pending, blocked (``GET /senders``)."""
        return Senders.from_json(self._transport.request("GET", "/senders").json())

    def get_validated_senders(self) -> list[str]:
        """Senders validated by our team, that you can use as ``Message.sender`` (``GET /senders``)."""
        return list(self.get_senders().validated)

    def get_pending_senders(self) -> list[str]:
        """Senders waiting for the validation of our team (``GET /senders``)."""
        return list(self.get_senders().pending)

    def get_blocked_senders(self) -> list[str]:
        """Senders refused by our team (``GET /senders``). Contact the support to know why."""
        return list(self.get_senders().blocked)

    def add_sender(self, sender: str) -> ListUpdateResult:
        """Add a sender (``POST /senders``). It may need to be validated by our team: until then it is pending.

        A refused sender is not an exception: the API answers "200 OK" with the reason in ``errors``
        (check ``ListUpdateResult.is_success``).

        Args:
            sender: Up to 11 characters, letters and digits only (no space, no accent).

        Returns:
            The added sender (``ok``), or the refused one with its reason (``errors``).
        """
        return self._update("POST", sender)

    def delete_sender(self, sender: str) -> ListUpdateResult:
        """Remove a sender (``DELETE /senders``).

        Returns:
            The removed sender (``ok``), or the refused one with its reason (``errors``). Empty, and so a
            success, when the API answers "204 No Content".
        """
        return self._update("DELETE", sender)

    def _update(self, method: str, sender: str) -> ListUpdateResult:
        return ListUpdateResult.from_json(self._transport.request(method, "/senders", {"sender": sender}).json())
