from .obj import Object

from datetime import datetime
from typing import Dict, Optional

import json
import os

class SessionTokens(Object):
    """
    Tokens of an authorized session, used to store it and to restore it later.

    Treat them like a password: anybody holding the refresh token
    has access to the account.

    Parameters:
        access_token (``str``):
            Short lived access token.

        refresh_token (``str``):
            Long lived token used to get new access tokens.

        expires_at (:py:obj:`~datetime.datetime`, *optional*):
            UTC time when the access token expires.

        device_id (``str``, *optional*):
            Device identifier the session was created with.
            It has to stay the same when refreshing.

        auth_type (``str``, *optional*):
            How the session was created, currently always ``device_code``.
    """
    VERSION = 1

    def __init__(
        self,
        access_token: str,
        refresh_token: str,
        expires_at: Optional[datetime] = None,
        device_id: Optional[str] = None,
        auth_type: Optional[str] = None,
    ):
        self.access_token: str = access_token
        self.refresh_token: str = refresh_token
        self.expires_at: Optional[datetime] = expires_at
        self.device_id: Optional[str] = device_id
        self.auth_type: Optional[str] = auth_type

    def to_dict(self) -> Dict:
        """Serialize to a JSON compatible dict. Contains the real tokens."""
        return {
            "version": self.VERSION,
            "access_token": self.access_token,
            "refresh_token": self.refresh_token,
            "expires_at": (
                self.expires_at.isoformat(timespec="seconds")
                if self.expires_at else None
            ),
            "device_id": self.device_id,
            "auth_type": self.auth_type,
        }

    @classmethod
    def from_dict(cls, data: Dict) -> "SessionTokens":
        expires_at = data.get("expires_at")
        return cls(
            access_token=data["access_token"],
            refresh_token=data["refresh_token"],
            expires_at=datetime.fromisoformat(expires_at) if expires_at else None,
            device_id=data.get("device_id"),
            auth_type=data.get("auth_type"),
        )

    def save(self, path: str) -> None:
        """Write the tokens as JSON to ``path`` (owner-only permissions where supported)."""
        tmp_path = f"{path}.tmp"
        fd = os.open(tmp_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(self.to_dict(), file, indent=2)
        os.replace(tmp_path, path)

    @classmethod
    def load(cls, path: str) -> "SessionTokens":
        """Read tokens written by :meth:`save`."""
        with open(path, "r", encoding="utf-8") as file:
            return cls.from_dict(json.load(file))
