"""The components of OxiSmsClient, one per domain of the API."""

from .exclusion_lists import BlacklistsAPI, BouncesAPI
from .history import HistoryAPI
from .send import SendAPI
from .senders import SendersAPI
from .tools import ToolsAPI
from .tracking import TrackingAPI
from .user import UserAPI

__all__ = ["BlacklistsAPI", "BouncesAPI", "HistoryAPI", "SendAPI", "SendersAPI", "ToolsAPI", "TrackingAPI", "UserAPI"]
