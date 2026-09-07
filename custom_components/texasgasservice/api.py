"""Minimal API client for the Texas Gas Service / ONE Gas customer portal.

Reverse-engineered from the portal's own Angular app JS bundle
(https://www.texasgasservice.com/dist/browser/main.js). Endpoints, request
bodies, and the response field names quoted in comments below were all read
directly out of that bundle's real destructuring code, not guessed. The
base URL and header name (see const.py) are confirmed live: an
unauthenticated POST to BASE_URL + "getaccountsummary" returns 400 "Missing
Authorization-Token" rather than 404. The response body shapes are still
unconfirmed against a real account.

Unlike MyWaterAdvisor, this portal gates login (and other sensitive actions)
behind Google reCAPTCHA Enterprise, so this client does not — and will not —
automate login. The session token must be captured once from a real browser
login and supplied via the config flow; see api.py's module docstring
continuation in config_flow.py for the exact steps.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re

import aiohttp

from .const import (
    BASE_URL,
    CULTURE,
    LDC_PROVIDER,
    RETRY_BACKOFF_BASE_SECONDS,
    RETRY_MAX_ATTEMPTS,
    RETRYABLE_HTTP_STATUSES,
    TOKEN_HEADER,
)

_LOGGER = logging.getLogger(__name__)

_TIMEOUT = aiohttp.ClientTimeout(total=15)
_NON_DIGIT_RE = re.compile(r"\D")


def _normalize_account_number(value: str) -> str:
    """Strip spaces/dashes, matching the portal's own validator (mK() in its
    JS), which does the same before checksum-validating the account number.
    Accepts input exactly as printed on a bill (e.g. "912345678-1234567")."""
    return _NON_DIGIT_RE.sub("", value)


class TexasGasServiceError(Exception):
    """Generic API error."""


class TexasGasServiceAuthError(TexasGasServiceError):
    """The session token was rejected or has expired.

    Recovery requires a human to log into the real portal again (past its
    reCAPTCHA gate) and capture a fresh token — this integration cannot
    recover from this on its own.
    """


async def _safe_json(resp: aiohttp.ClientResponse):
    text = await resp.text()
    if not text:
        return {}
    try:
        return json.loads(text)
    except ValueError:
        return {}


class TexasGasServiceClient:
    """Talks to the ONE Gas / Texas Gas Service customer portal API."""

    def __init__(self, session: aiohttp.ClientSession, token: str) -> None:
        self._session = session
        self._token = token

    @property
    def token(self) -> str:
        """The current session token, possibly refreshed since construction."""
        return self._token

    @token.setter
    def token(self, value: str) -> None:
        self._token = value

    async def _post(self, path: str, body: dict | None = None) -> dict:
        headers = {
            TOKEN_HEADER: self._token,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        url = f"{BASE_URL}{path}"
        payload = {
            "auditInfo": {"ldcProvider": LDC_PROVIDER},
            "company": LDC_PROVIDER,
            "culture": CULTURE,
            "ldcProvider": LDC_PROVIDER,
            **(body or {}),
        }

        for attempt in range(1, RETRY_MAX_ATTEMPTS + 1):
            is_last_attempt = attempt == RETRY_MAX_ATTEMPTS
            try:
                async with self._session.post(
                    url, json=payload, headers=headers, timeout=_TIMEOUT
                ) as resp:
                    # Sliding session: the portal's own client always adopts a
                    # refreshed token from this response header when present,
                    # on every call, before even checking the status code.
                    refreshed = resp.headers.get(TOKEN_HEADER)
                    if refreshed:
                        self._token = refreshed

                    if resp.status in (401, 403):
                        raise TexasGasServiceAuthError(
                            f"Request to {url} was rejected ({resp.status}) — "
                            "the session token is invalid or has expired"
                        )

                    if resp.status in RETRYABLE_HTTP_STATUSES and not is_last_attempt:
                        delay = RETRY_BACKOFF_BASE_SECONDS * attempt
                        if resp.status == 429:
                            retry_after = resp.headers.get("Retry-After")
                            if retry_after is not None:
                                try:
                                    delay = float(retry_after)
                                except ValueError:
                                    pass
                        _LOGGER.debug(
                            "Texas Gas Service: %s returned %s, retrying in %.1fs (attempt %s/%s)",
                            path,
                            resp.status,
                            delay,
                            attempt,
                            RETRY_MAX_ATTEMPTS,
                        )
                        await asyncio.sleep(delay)
                        continue

                    if resp.status >= 400:
                        body_text = await resp.text()
                        raise TexasGasServiceError(f"Request to {url} failed: {resp.status} {body_text!r}")

                    return await _safe_json(resp)
            except (asyncio.TimeoutError, aiohttp.ClientError) as err:
                if is_last_attempt:
                    raise TexasGasServiceError(
                        f"Request to {url} failed after {attempt} attempts: {err}"
                    ) from err
                _LOGGER.debug(
                    "Texas Gas Service: %s failed (%s), retrying (attempt %s/%s)",
                    path,
                    err,
                    attempt,
                    RETRY_MAX_ATTEMPTS,
                )
                await asyncio.sleep(RETRY_BACKOFF_BASE_SECONDS * attempt)

        # Unreachable: the loop above always either returns or raises on its
        # last attempt.
        raise TexasGasServiceError(f"Request to {url} failed: exhausted all retry attempts")

    async def async_get_account_summary(self, billing_account_number: str) -> dict:
        """POST getaccountsummary — body confirmed: {billingAccountNumber}.

        Response is expected to include a "services" array (each with an
        "id" used as serviceId elsewhere) based on the app's own Redux
        selectors, but the account-summary response shape itself was never
        directly observed in the JS — only referenced indirectly. Treat its
        exact shape as unconfirmed until tested live.
        """
        return await self._post(
            "getaccountsummary", {"billingAccountNumber": _normalize_account_number(billing_account_number)}
        )

    async def async_get_usage_history(
        self, billing_account_number: str, service_id, number_of_months: int
    ) -> dict:
        """POST getusagehistoryextended — body confirmed: {billingAccountNumber,
        serviceId, numberOfMonths}.

        Confirmed response shape (from real destructuring code in the JS):
        {"unitOfMeasure": <str>, "meterSerialNumber": <str>, "serviceId": <...>,
         "usageDetails": [{"chargeDate": <...>, "daysOfService": <int>,
                            "billedUsage": <number>, "billedCharge": <number>}, ...]}
        """
        return await self._post(
            "getusagehistoryextended",
            {
                "billingAccountNumber": _normalize_account_number(billing_account_number),
                "serviceId": service_id,
                "numberOfMonths": number_of_months,
            },
        )
