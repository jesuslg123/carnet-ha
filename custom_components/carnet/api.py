"""The one call Home Assistant makes to Carnet's backend."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import aiohttp


class CarnetError(Exception):
    """The backend could not be reached or gave an unexpected answer."""


class CarnetAuthError(CarnetError):
    """The token is unknown or was revoked in the web app."""


class CarnetApi:
    """Reads the Vehicles a Home Assistant token can see."""

    def __init__(self, session: aiohttp.ClientSession, url: str, key: str, token: str) -> None:
        self._session = session
        self._url = f"{url.rstrip('/')}/rest/v1/rpc/ha_state"
        self._key = key
        self._token = token

    async def state(self, since: datetime | None = None) -> dict[str, Any]:
        """Everything Home Assistant shows; with [since], also the distance and fuel of each hour from then on."""
        body: dict[str, Any] = {"token": self._token}
        if since is not None:
            body["since"] = since.isoformat()
        try:
            async with self._session.post(
                self._url, json=body, headers={"apikey": self._key}, timeout=aiohttp.ClientTimeout(total=60)
            ) as response:
                status = response.status
                data = await response.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise CarnetError(str(err) or type(err).__name__) from err
        if status >= 400:
            message = data.get("message") if isinstance(data, dict) else None
            if message == "unknown_token":
                raise CarnetAuthError(message)
            raise CarnetError(message or f"HTTP {status}")
        if not isinstance(data, dict) or data.get("schema") != 1:
            raise CarnetError("Unsupported answer; update the Carnet integration")
        return data
