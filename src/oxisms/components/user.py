"""Your OxiSMS account."""

from __future__ import annotations

from ..objects import User
from ._base import Component


class UserAPI(Component):
    """Your OxiSMS account. Reached with ``client.user_api``. API route: https://api.oxisms.com/doc/#/user"""

    def get_user(self) -> User:
        """Information about your account: company name, remaining credits and their last day of validity,
        rates per destination (``GET /user``).

        Raises:
            OxiSmsError: Code 401 if your API login or password is wrong.
        """
        return User.from_json(self._transport.request("GET", "/user").json())
