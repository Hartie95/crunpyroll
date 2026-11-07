from .methods import Methods
from .utils import (
    get_api_headers,
    DEVICE_ID,
    DEVICE_NAME,
    DEVICE_TYPE
)

from .session import Session, DeviceCodeCallback, TokensChangedCallback
from .errors import CrunpyrollException, RefreshTokenExpired
from .enums import APIHost
from .types.obj import Object
from .types.session_tokens import SessionTokens

from typing import (
    Union, Optional,
    Dict
)

import httpx
import json

class Client(Object, Methods):
    """Initialize Crunchyroll Client
    
    Parameters:
        email (``str``, *optional*):
            Email or username of the account.
            Not needed when logging in with a device code or restoring ``tokens``.
        password (``str``, *optional*):
            Password of the account.
            Not needed when logging in with a device code or restoring ``tokens``.
        tokens (:obj:`~crunpyroll.types.SessionTokens`, *optional*):
            Tokens of a previous session. :meth:`start` restores this session
            instead of logging in again. Use :attr:`tokens` to get them.
        on_tokens_changed (``Callable``, *optional*):
            Sync or async callable, called with the new
            :obj:`~crunpyroll.types.SessionTokens` after every login and token refresh.
            Use it to keep a stored session up to date.
        preferred_audio_language (``str``, *optional*):
            The audio language to use in Crunchyroll.
            Default to 'ja-JP'
        locale (``str``, *optional*):
            The language to use in Crunchyroll.
            Default to 'en-US'
        device_id (``str``, *optional*):
            The device identifier to use, in string form, e.g. '01234567-89AB-CDEF-0123-456789ABCDEF' where the 32 hexadecimal digits represent the UUID.
            Default to a random UUID
        device_name (``str``, *optional*):
            The device name to use (Crunchyroll app uses [About phone → Device name] field).
        device_type (``str``, *optional*):
            The device type to use (Crunchyroll app uses Manufacturer + Model).
        proxies (``str`` | ``dict``, *optional*):
            Proxies for HTTP requests.
            Default to None
    """
    def __init__(
        self,
        *,
        email: Optional[str] = None,
        password: Optional[str] = None,
        tokens: Optional[SessionTokens] = None,
        on_tokens_changed: Optional[TokensChangedCallback] = None,
        preferred_audio_language: str = "ja-JP",
        locale: str = "en-US",
        device_id: str = DEVICE_ID,
        device_name: str = DEVICE_NAME,
        device_type: str = DEVICE_TYPE,
        proxies: Union[Dict, str] = None,
        public_token: str = None
    ) -> None:
        self.email: str = email
        self.password: str = password
        self.preferred_audio_language: str = preferred_audio_language
        self.locale: str = locale
        self.device_id: str = device_id
        self.device_name: str = device_name
        self.device_type: str = device_type
        self.public_token = public_token
        self._initial_tokens: Optional[SessionTokens] = tokens

        self.http = httpx.AsyncClient(proxy=proxies, timeout=15)
        self.session = Session(self, on_tokens_changed=on_tokens_changed)

    @property
    def tokens(self) -> Optional[SessionTokens]:
        """Current session tokens, or None if not authorized yet.
        Store them and pass them as ``tokens`` to a new client to restore the session."""
        return self.session.export_tokens()

    async def start(
        self,
        device_code_callback: Optional[DeviceCodeCallback] = None
    ):
        """Start the client and authorize the session.

        Uses the first one available: the stored ``tokens``, email and password,
        or the device code login. If the stored tokens can no longer be refreshed
        it falls back to the other methods, or raises
        :class:`~crunpyroll.errors.RefreshTokenExpired` if there are none.

        Parameters:
            device_code_callback (``Callable``, *optional*):
                Sync or async callable ``(code, state)`` with a
                :obj:`~crunpyroll.types.DeviceCode` and a
                :obj:`~crunpyroll.enums.DeviceAuthState`. Providing it enables
                the device code login, where the user enters the code
                on the activation page.
        """
        if self.session.is_authorized:
            raise CrunpyrollException("Client is already authorized and started.")
        can_login = bool(self.email and self.password) or device_code_callback is not None
        if self._initial_tokens is not None:
            tokens, self._initial_tokens = self._initial_tokens, None
            self.session.load_tokens(tokens)
            try:
                await self.session.retrieve()
                return True
            except RefreshTokenExpired:
                self.session.clear()
                if not can_login:
                    raise
        if self.email and self.password:
            return await self.session.authorize()
        if device_code_callback is not None:
            await self.session.login_with_device_code(device_code_callback)
            return True
        raise CrunpyrollException(
            "No way to log in: pass tokens, email and password, or a device_code_callback."
        )

    @staticmethod
    def parse_response(
        response: httpx.Response,
        *,
        method: str = "GET",
    ) -> Optional[Union[Dict, str, bytes]]:
        status_code = response.status_code
        text_content = response.text
        message = f"[{status_code}] {text_content}"
        try:
            content = response.json()
        except json.JSONDecodeError:
            content = response.text
        except UnicodeDecodeError:
            content = response.content
        if status_code == 200:
            return content
        if status_code == 204 and method in {"PUT", "DELETE"}:
            return content
        raise CrunpyrollException(message)

    async def api_request(
        self,
        method: str,
        endpoint: str,
        host: APIHost = APIHost.BETA,
        url: str = None,
        params: Dict = None,
        headers: Dict = None,
        payload: Dict = None,
        json_payload: Dict = None,
        include_session: bool = True,
        allow_refresh_on_401: bool = True,
        raw: bool = False,
    ) -> Optional[Union[Dict, httpx.Response]]:
        if not url:
            url = "https://" + host.value + "/" + endpoint
        api_headers = get_api_headers(headers)
        if self.session.is_authorized and include_session:
            api_headers.update(self.session.authorization_header)
        response = await self.http.request(
            method=method,
            url=url,
            params=params,
            headers=api_headers,
            data=payload,
            json=json_payload
        )

        should_try_refresh = (
            response.status_code == 401
            and allow_refresh_on_401
            and include_session
            and endpoint != "auth/v1/token"
            and self.session.is_authorized
        )

        if should_try_refresh:
            await self.session.refresh()

            refreshed_headers = get_api_headers(headers)
            if self.session.is_authorized:
                refreshed_headers.update(self.session.authorization_header)

            response = await self.http.request(
                method=method,
                url=url,
                params=params,
                headers=refreshed_headers,
                data=payload,
                json=json_payload
            )
        if raw:
            return response
        return Client.parse_response(response, method=method)
    
    async def manifest_request(
        self,
        url: str,
        headers: Dict = None,
    ) -> str:
        api_headers = get_api_headers(headers)
        if self.session.is_authorized:
            api_headers.update(self.session.authorization_header)
        response = await self.http.request(
            method="GET",
            url=url,
            headers=api_headers,
        )
        return Client.parse_response(response)
