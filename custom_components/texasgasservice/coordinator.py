"""Data update coordinator for Texas Gas Service."""
from __future__ import annotations

import asyncio
import logging
from datetime import timedelta

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import TexasGasServiceAuthError, TexasGasServiceClient, TexasGasServiceError
from .const import DEFAULT_MONTHS_OF_HISTORY, DOMAIN, UPDATE_INTERVAL_MINUTES
from .statistics import async_backfill_usage_statistics, compute_usage_signature
from .util import parse_date_value

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 1

_SERVICE_ID_KEYS = ("id", "serviceId", "service_id")


def _extract_service_id(account_summary: dict, *, warn_if_missing: bool = True):
    if not isinstance(account_summary, dict):
        return None
    services = account_summary.get("services")
    if not isinstance(services, list) or not services:
        return None
    first = services[0]
    if not isinstance(first, dict):
        return None
    for key in _SERVICE_ID_KEYS:
        if key in first:
            return first[key]
    if warn_if_missing:
        _LOGGER.warning(
            "TexasGasService: could not find a service id field. Service object keys: %s",
            list(first.keys()),
        )
    return None


def _extract_current_bill(account_summary: dict) -> dict:
    if not isinstance(account_summary, dict):
        return {}
    bill = account_summary.get("currentBill")
    return bill if isinstance(bill, dict) else {}


def _extract_current_state(account_summary: dict) -> dict:
    if not isinstance(account_summary, dict):
        return {}
    state = account_summary.get("currentState")
    return state if isinstance(state, dict) else {}


def _latest_usage_detail(usage: dict) -> dict | None:
    details = usage.get("usageDetails")
    if not isinstance(details, list) or not details:
        return None
    parsed = [(d, parse_date_value(d.get("chargeDate"))) for d in details if isinstance(d, dict)]
    with_dates = [p for p in parsed if p[1] is not None]
    if with_dates:
        return max(with_dates, key=lambda p: p[1])[0]
    # Fall back to whatever the API returned last, unsorted, if none of the
    # chargeDate values parsed under either guessed format.
    return details[-1] if isinstance(details[-1], dict) else None


class TexasGasServiceCoordinator(DataUpdateCoordinator):
    """Polls account summary + usage history, keeping the sliding session alive."""

    def __init__(self, hass: HomeAssistant, entry_id: str, token: str, billing_account_number: str) -> None:
        super().__init__(
            hass, _LOGGER, name=DOMAIN, update_interval=timedelta(minutes=UPDATE_INTERVAL_MINUTES)
        )
        self.client = TexasGasServiceClient(async_get_clientsession(hass), token)
        self._billing_account_number = billing_account_number
        self._entry_id = entry_id
        self._config_token = token
        self._store = Store(hass, STORAGE_VERSION, f"{DOMAIN}_{entry_id}")
        self._service_id = None
        self._service_id_warning_logged = False
        self._usage_hash = None

    async def async_load(self) -> None:
        stored = await self._store.async_load()
        if not stored:
            return
        # Only trust the stored (sliding-session-refreshed) token if it was
        # saved under the same config-entry token we were just constructed
        # with. If the config entry's token has since changed (e.g. a reauth
        # with a freshly captured token), that new token must win — otherwise
        # this would silently resurrect the expired token reauth just replaced.
        stored_token = stored.get("token")
        if stored_token and stored.get("config_token") == self._config_token:
            self.client.token = stored_token
        self._service_id = stored.get("service_id")
        self._usage_hash = stored.get("usage_hash")

    async def _async_save(self) -> None:
        await self._store.async_save(
            {
                "token": self.client.token,
                "config_token": self._config_token,
                "service_id": self._service_id,
                "usage_hash": self._usage_hash,
            }
        )

    async def _async_fetch_summary(self) -> dict:
        try:
            summary = await self.client.async_get_account_summary(self._billing_account_number)
        except TexasGasServiceAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except TexasGasServiceError as err:
            raise UpdateFailed(str(err)) from err

        if not isinstance(summary, dict):
            raise UpdateFailed(
                "Texas Gas Service returned no account data — verify the billing account number is correct"
            )
        return summary

    async def _async_fetch_usage(self) -> dict | None:
        try:
            return await self.client.async_get_usage_history(
                self._billing_account_number, self._service_id, DEFAULT_MONTHS_OF_HISTORY
            )
        except TexasGasServiceAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except TexasGasServiceError as err:
            _LOGGER.debug("TexasGasService: usage history fetch failed (non-fatal): %s", err)
            return None

    async def _async_update_data(self) -> dict:
        if self._service_id is None:
            # First run (or the service id was never found): usage history
            # needs the service id, which only comes from the summary, so
            # these have to happen in sequence.
            summary = await self._async_fetch_summary()
            self._service_id = _extract_service_id(summary, warn_if_missing=not self._service_id_warning_logged)
            if self._service_id is None:
                self._service_id_warning_logged = True

            # Persist right away: the sliding-session mechanism may have already
            # refreshed the token on the call above, and that refresh would be
            # lost if the usage-history call below raises an auth failure before
            # the end-of-cycle save runs.
            await self._async_save()

            usage = await self._async_fetch_usage() if self._service_id is not None else None
        else:
            # Steady state: the service id is already known, so usage history
            # doesn't depend on this poll's summary response — fetch both
            # concurrently instead of waiting on them one after another.
            summary_result, usage_result = await asyncio.gather(
                self._async_fetch_summary(), self._async_fetch_usage(), return_exceptions=True
            )

            # Persist immediately: either call may have refreshed the sliding-
            # session token even though we haven't checked for errors yet.
            await self._async_save()

            if isinstance(summary_result, BaseException):
                raise summary_result
            if isinstance(usage_result, BaseException):
                raise usage_result
            summary, usage = summary_result, usage_result

        if isinstance(usage, dict):
            usage_hash = compute_usage_signature(usage)
            if usage_hash != self._usage_hash:
                async_backfill_usage_statistics(self.hass, self._entry_id, usage)
                self._usage_hash = usage_hash

        # Persist again in case the usage-history call itself refreshed the
        # token, or the usage hash above changed.
        await self._async_save()

        latest = _latest_usage_detail(usage) if isinstance(usage, dict) else None
        current_bill = _extract_current_bill(summary)
        current_state = _extract_current_state(summary)
        due_date = parse_date_value(current_bill.get("dueDate"))

        return {
            "account_summary": summary,
            "usage_raw": usage,
            "unit_of_measurement": usage.get("unitOfMeasure") if isinstance(usage, dict) else None,
            "meter_serial_number": usage.get("meterSerialNumber") if isinstance(usage, dict) else None,
            "latest_usage": latest.get("billedUsage") if latest else None,
            "latest_charge": latest.get("billedCharge") if latest else None,
            "latest_charge_date": latest.get("chargeDate") if latest else None,
            "latest_days_of_service": latest.get("daysOfService") if latest else None,
            "amount_due": current_bill.get("totalAmountDue"),
            "bill_due_date": due_date.date() if due_date else None,
            "autopay_enabled": bool(current_state.get("isEnrolledInAutomaticBankDraft"))
            or bool(current_state.get("isEnrolledInCreditCardAutoPay")),
            "payment_arrangement_active": bool(current_state.get("hasActivePayArrangement")),
        }
