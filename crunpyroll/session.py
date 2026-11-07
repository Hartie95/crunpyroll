import asyncio
import inspect
from datetime import datetime, timedelta
from typing import Awaitable, Callable, Optional, Union

import httpx

from .enums import APIHost, DeviceAuthState
from .errors import (
    ClientNotAuthorized,
    CrunpyrollException,
    DeviceAuthDenied,
    DeviceAuthError,
    DeviceCodeExpired,
    RefreshTokenExpired,
)
from .types.device_code import DeviceCode
from .types.session_tokens import SessionTokens
from .utils import (
    PUBLIC_TOKEN, DEVICE_AUTH_TOKEN, USER_AGENT, get_date
)

import crunpyroll

AUTH_PASSWORD = "password"
AUTH_DEVICE_CODE = "device_code"

DeviceCodeCallback = Callable[[DeviceCode, DeviceAuthState], Union[None, Awaitable[None]]]
TokensChangedCallback = Callable[[SessionTokens], Union[None, Awaitable[None]]]

async def _call(callback, *args) -> None:
    """Call a sync or async callback."""
    if callback is None:
        return
    result = callback(*args)
    if inspect.isawaitable(result):
        await result

class Session:
    def __init__(
        self,
        client: "crunpyroll.Client",
        on_tokens_changed: Optional[TokensChangedCallback] = None
    ):
        self._client: crunpyroll.Client = client
        self._on_tokens_changed = on_tokens_changed

        self.access_token: str = None
        self.refresh_token: str = None
        self.expiration: datetime = None
        self.auth_type: str = None

    @property
    def is_authorized(self):
        return bool(self.access_token and self.refresh_token)
    
    @property
    def authorization_header(self):
        return {"Authorization": f"Bearer {self.access_token}",
                "User-Agent":f"{USER_AGENT}",
                "Cookie":f'etp_rt={self.refresh_token}'
                }
    
    async def retrieve(self) -> None:
        if not self.is_authorized:
            raise ClientNotAuthorized("Client is not authorized yet.")
        date = get_date()
        if date >= self.expiration:
            await self.refresh()

    async def get_public_token(self) -> Optional[str]:
        # Refresh tokens are bound to the client that issued them,
        # so the refresh has to use the same credentials as the login.
        if self.auth_type == AUTH_DEVICE_CODE:
            return DEVICE_AUTH_TOKEN
        return self._client.public_token or PUBLIC_TOKEN

    # --- token storage -------------------------------------------------

    def export_tokens(self) -> Optional[SessionTokens]:
        """Current tokens, or None if the session is not authorized."""
        if not self.is_authorized:
            return None
        return SessionTokens(
            access_token=self.access_token,
            refresh_token=self.refresh_token,
            expires_at=self.expiration,
            device_id=self._client.device_id,
            auth_type=self.auth_type,
        )

    def load_tokens(self, tokens: SessionTokens) -> None:
        """Restore a stored session. Expired access tokens are refreshed on the next request."""
        self.access_token = tokens.access_token
        self.refresh_token = tokens.refresh_token
        # unknown expiration: treat as expired, so it is refreshed right away
        self.expiration = tokens.expires_at or get_date()
        self.auth_type = tokens.auth_type or AUTH_PASSWORD
        if tokens.device_id:
            self._client.device_id = tokens.device_id

    def clear(self) -> None:
        self.access_token = None
        self.refresh_token = None
        self.expiration = None
        self.auth_type = None

    async def _apply_token_response(self, response: dict, auth_type: str) -> None:
        self.access_token = response["access_token"]
        # keep the old refresh token if the server did not rotate it
        self.refresh_token = response.get("refresh_token") or self.refresh_token
        self.expiration = get_date() + timedelta(
            seconds=float(response["expires_in"])
        )
        self.auth_type = auth_type
        await _call(self._on_tokens_changed, self.export_tokens())

    # --- password login / refresh --------------------------------------
    
    async def authorize(self) -> Optional[bool]:
        if not (self._client.email and self._client.password):
            raise CrunpyrollException("Email and password are required for password login.")
        # the public token depends on the auth type
        self.auth_type = AUTH_PASSWORD
        response = await self._client.api_request(
            method="POST",
            endpoint="auth/v1/token",
            headers={
                "Authorization": f"Basic {await self.get_public_token()}"
            },
            payload={
                "username": self._client.email,
                "password": self._client.password,
                "grant_type": "password",
                "scope": "offline_access",
                "device_id": self._client.device_id,
                "device_name": self._client.device_name,
                "device_type": self._client.device_type
            },
            include_session=False,
            allow_refresh_on_401=False,

        )
        await self._apply_token_response(response, AUTH_PASSWORD)
        return True
    
    async def refresh(self) -> Optional[bool]:
        response = await self._client.api_request(
            method="POST",
            endpoint="auth/v1/token",
            headers={
                "Authorization": f"Basic {await self.get_public_token()}"
            },
            payload={
                "refresh_token": self.refresh_token,
                "grant_type": "refresh_token",
                "scope": "offline_access",
                "device_id": self._client.device_id,
                "device_name": self._client.device_name,
                "device_type": self._client.device_type
            },
            include_session=False,
            allow_refresh_on_401=False,
            raw=True,
        )
        if response.status_code in (400, 401):
            raise RefreshTokenExpired(f"[{response.status_code}] {response.text}")
        content = self._client.parse_response(response, method="POST")
        await self._apply_token_response(content, self.auth_type or AUTH_PASSWORD)
        return True

    # --- device code login ---------------------------------------------

    async def request_device_code(self) -> DeviceCode:
        response = await self._client.api_request(
            method="POST",
            endpoint="auth/v1/device/code",
            host=APIHost.WEB,
            headers={"Authorization": f"Basic {DEVICE_AUTH_TOKEN}"},
            payload={},
            include_session=False,
            allow_refresh_on_401=False,
        )
        if (
            not isinstance(response, dict)
            or "device_code" not in response
            or "user_code" not in response
        ):
            raise DeviceAuthError(f"Invalid device code response: {response}")
        return DeviceCode(response, now=get_date())

    async def login_with_device_code(
        self,
        callback: Optional[DeviceCodeCallback] = None,
        *,
        min_interval: float = 5,
        max_interval: float = 30,
        max_network_errors: int = 3,
    ) -> SessionTokens:
        """
        Log in using the device activation flow.

        Requests a device code, calls ``callback(code, state)`` so the code can
        be shown to the user, then polls until the code was activated
        and finishes the session setup. The callback may be sync or async and is
        called with CODE_READY once, PENDING after every poll that is still
        waiting and with a final state (SUCCESS, EXPIRED, DENIED or ERROR) at the end.
        Raise an exception inside the callback, or cancel the task, to abort the login.

        Returns:
            :obj:`~crunpyroll.types.SessionTokens`:
                The tokens of the new session.
        """
        code = await self.request_device_code()
        await _call(callback, code, DeviceAuthState.CODE_READY)

        loop = asyncio.get_running_loop()
        deadline = loop.time() + code.expires_in
        # never poll faster than min_interval, whatever the server suggests
        interval = max(code.interval, min_interval)
        network_errors = 0

        while loop.time() < deadline:
            await asyncio.sleep(interval)
            try:
                response = await self._client.api_request(
                    method="POST",
                    endpoint="auth/v1/device/token",
                    host=APIHost.WEB,
                    headers={
                        "Authorization": f"Basic {DEVICE_AUTH_TOKEN}",
                        "Accept": "application/json",
                        "Content-Type": "application/json",
                    },
                    json_payload={"device_code": code.device_code},
                    include_session=False,
                    allow_refresh_on_401=False,
                    raw=True,
                )
            except httpx.TransportError as e:
                network_errors += 1
                if network_errors >= max_network_errors:
                    await _call(callback, code, DeviceAuthState.ERROR)
                    raise DeviceAuthError(f"Network error while polling: {e}") from e
                await _call(callback, code, DeviceAuthState.PENDING)
                continue
            network_errors = 0

            error = ""
            if response.status_code == 204:
                pass # acknowledged, tokens not ready yet
            elif response.status_code == 200:
                content = response.json()
                if not isinstance(content, dict) or "access_token" not in content:
                    await _call(callback, code, DeviceAuthState.ERROR)
                    raise DeviceAuthError("Invalid token response, access_token is missing")
                await self._apply_token_response(content, AUTH_DEVICE_CODE)
                await _call(callback, code, DeviceAuthState.SUCCESS)
                return self.export_tokens()
            elif response.status_code == 400:
                try:
                    body = response.json()
                    error = body.get("error", "") if isinstance(body, dict) else ""
                except ValueError:
                    error = ""
                if "expired_token" in error:
                    break
                if "access_denied" in error:
                    await _call(callback, code, DeviceAuthState.DENIED)
                    raise DeviceAuthDenied("The user denied the device activation")
                if "slow_down" in error:
                    interval = min(interval + 5, max_interval)
                elif "authorization_pending" not in error:
                    await _call(callback, code, DeviceAuthState.ERROR)
                    raise DeviceAuthError(f"Device authentication error: {error or response.text}")
            else:
                await _call(callback, code, DeviceAuthState.ERROR)
                raise DeviceAuthError(f"[{response.status_code}] {response.text}")

            await _call(callback, code, DeviceAuthState.PENDING)

        await _call(callback, code, DeviceAuthState.EXPIRED)
        raise DeviceCodeExpired("The device code expired before it was activated")
