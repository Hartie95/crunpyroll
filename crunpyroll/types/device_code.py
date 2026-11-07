from .obj import Object

from datetime import datetime, timedelta
from typing import Dict

DEFAULT_VERIFICATION_URI = "https://www.crunchyroll.com/activate"

class DeviceCode(Object):
    """
    Device code issued for the device activation login.

    Parameters:
        device_code (``str``):
            Secret code used by the library to poll for the login result.

        user_code (``str``):
            Code the user has to enter on the activation page.

        verification_uri (``str``):
            Page where the user enters the code.

        verification_uri_complete (``str``, *optional*):
            Activation page with the code already filled in, if provided.

        expires_in (``int``):
            Seconds the code is valid for.

        interval (``float``):
            Initial polling interval in seconds. The API returns it in
            milliseconds (e.g. ``500``), so it is converted.

        expires_at (:py:obj:`~datetime.datetime`):
            UTC time when the code expires.
    """
    def __init__(self, data: Dict, now: datetime):
        self.device_code: str = data["device_code"]
        self.user_code: str = data["user_code"]
        self.verification_uri: str = data.get("verification_uri") or DEFAULT_VERIFICATION_URI
        self.verification_uri_complete: str = data.get("verification_uri_complete")
        self.expires_in: int = int(data.get("expires_in") or 300)
        self.interval: float = self._interval_to_seconds(data.get("interval"))
        self.expires_at: datetime = now + timedelta(seconds=self.expires_in)

    @staticmethod
    def _interval_to_seconds(value) -> float:
        # RFC 8628 specifies seconds, but Crunchyroll sends milliseconds (e.g. 500).
        # No sane polling interval in seconds is this large, so treat it as ms.
        if not value:
            return 5.0
        value = float(value)
        return value / 1000 if value >= 100 else value
