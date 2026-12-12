"""Minimal client for the Veeam ONE REST API.

Authentication follows the Veeam ONE 13 REST API flow documented at
https://helpcenter.veeam.com/references/one/13/rest :

1. POST /api/token with form-encoded grant_type=password to obtain a bearer
   token (port 1239 by default).
2. Send the token in the ``Authorization: Bearer`` header on every request.
3. On 401 (expired token), re-authenticate once and retry.

Resource paths are versioned: /api/v<version>/<collection> (current: 2.4).
"""

from __future__ import annotations

import time
from typing import Any

import requests

DEFAULT_API_VERSION = "2.4"


class VoneAuthError(RuntimeError):
    """Raised when authentication with the Veeam ONE server fails."""


class VoneAPIError(RuntimeError):
    """Raised when the Veeam ONE server returns an error response."""


class VoneClient:
    """Small synchronous wrapper around the Veeam ONE REST API (read-oriented)."""

    def __init__(
        self,
        base_url: str,
        username: str,
        password: str,
        *,
        verify_tls: bool = True,
        api_version: str = DEFAULT_API_VERSION,
        timeout: float = 30.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.username = username
        self.password = password
        self.verify_tls = verify_tls
        self.api_version = api_version
        self.timeout = timeout

        self._token: str | None = None
        self._token_expiry: float = 0.0

    # ------------------------------------------------------------------ auth

    def _authenticate(self) -> None:
        url = f"{self.base_url}/api/token"
        data = {
            "grant_type": "password",
            "username": self.username,
            "password": self.password,
        }
        try:
            resp = requests.post(
                url,
                data=data,
                verify=self.verify_tls,
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise VoneAuthError(f"Cannot reach {url}: {exc}") from exc

        if resp.status_code != 200:
            raise VoneAuthError(
                f"Authentication failed ({resp.status_code}): {resp.text[:300]}"
            )

        payload = resp.json()
        self._token = payload["access_token"]
        # Default to 15 minutes when the server does not state an expiry.
        self._token_expiry = time.time() + int(payload.get("expires_in", 900)) - 30

    # ----------------------------------------------------------------- calls

    def get(self, collection: str, params: dict[str, Any] | None = None) -> Any:
        """GET a versioned resource collection, e.g. get("alarms/triggeredAlarms").

        Query parameters use the Veeam ONE naming: Offset, Limit, Sort, Filter, Select.
        """
        path = f"/api/v{self.api_version}/{collection.lstrip('/')}"
        for attempt in (1, 2):
            if not self._token or time.time() >= self._token_expiry:
                self._authenticate()

            headers = {
                "Authorization": f"Bearer {self._token}",
                "Accept": "application/json",
            }
            try:
                resp = requests.get(
                    f"{self.base_url}{path}",
                    params=params,
                    headers=headers,
                    verify=self.verify_tls,
                    timeout=self.timeout,
                )
            except requests.RequestException as exc:
                raise VoneAPIError(f"Request to {path} failed: {exc}") from exc

            if resp.status_code == 401 and attempt == 1:
                # Token rejected (expired or revoked): re-authenticate and retry.
                self._token = None
                continue

            if resp.status_code == 403:
                raise VoneAPIError(
                    f"{path} returned 403 — the account role may not permit this "
                    "operation (some tags require a Veeam ONE Administrator)."
                )

            if resp.status_code >= 400:
                raise VoneAPIError(f"{path} returned {resp.status_code}: {resp.text[:300]}")

            return resp.json()

        raise VoneAPIError(f"{path} failed after re-authentication")


def build_base_url(host: str, port: int | None = None) -> str:
    """Normalize user input into a base URL.

    Accepts either a full URL ("https://one-srv.example.com:1239") or a bare
    hostname/IP plus an optional port. Defaults to HTTPS on port 1239 (the
    Veeam ONE Web Services REST port).
    """
    host = host.strip()
    if host.startswith(("http://", "https://")):
        return host.rstrip("/")
    scheme = "https://"
    port_part = f":{port}" if port else ""
    return f"{scheme}{host}{port_part}"