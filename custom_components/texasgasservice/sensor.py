"""Sensor platform for Texas Gas Service."""
from __future__ import annotations

import logging
from datetime import date

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CURRENCY_DOLLAR
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import TexasGasServiceConfigEntry
from .entity import TexasGasServiceEntity

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant, entry: TexasGasServiceConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        [
            TexasGasServiceLatestUsageSensor(coordinator, entry),
            TexasGasServiceLatestChargeSensor(coordinator, entry),
            TexasGasServiceMeterSerialSensor(coordinator, entry),
            TexasGasServiceAmountDueSensor(coordinator, entry),
            TexasGasServiceBillDueDateSensor(coordinator, entry),
            TexasGasServiceDebugSensor(coordinator, entry),
        ]
    )


class TexasGasServiceLatestUsageSensor(TexasGasServiceEntity, SensorEntity):
    """Billed usage for the most recent billing cycle.

    No device_class is set deliberately: the API's own unitOfMeasure string
    (e.g. "CCF", "Therms" — unconfirmed which) is passed through as-is rather
    than guessed-and-possibly-wrong, since HA validates device_class against
    a fixed unit set and an unrecognized string would raise a startup
    warning like the one hit earlier in this same session. Revisit once a
    real account shows the actual unit string.
    """

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:fire"
    _attr_name = "Latest Billed Usage"

    def __init__(self, coordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_latest_usage"

    @property
    def native_value(self) -> float | None:
        if not self.coordinator.data:
            return None
        return self.coordinator.data.get("latest_usage")

    @property
    def native_unit_of_measurement(self) -> str | None:
        return (self.coordinator.data or {}).get("unit_of_measurement")

    @property
    def extra_state_attributes(self) -> dict:
        data = self.coordinator.data or {}
        return {
            "charge_date": data.get("latest_charge_date"),
            "days_of_service": data.get("latest_days_of_service"),
        }


class TexasGasServiceLatestChargeSensor(TexasGasServiceEntity, SensorEntity):
    """Billed amount for the most recent billing cycle."""

    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_native_unit_of_measurement = CURRENCY_DOLLAR
    _attr_icon = "mdi:currency-usd"
    _attr_name = "Latest Bill Amount"

    def __init__(self, coordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_latest_charge"

    @property
    def native_value(self) -> float | None:
        if not self.coordinator.data:
            return None
        return self.coordinator.data.get("latest_charge")


class TexasGasServiceMeterSerialSensor(TexasGasServiceEntity, SensorEntity):
    """The physical gas meter's serial number."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:identifier"
    _attr_name = "Meter Serial Number"

    def __init__(self, coordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_meter_serial"

    @property
    def native_value(self) -> str | None:
        if not self.coordinator.data:
            return None
        return self.coordinator.data.get("meter_serial_number")


class TexasGasServiceAmountDueSensor(TexasGasServiceEntity, SensorEntity):
    """Total amount currently due on the account."""

    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_native_unit_of_measurement = CURRENCY_DOLLAR
    _attr_icon = "mdi:cash-clock"
    _attr_name = "Amount Due"

    def __init__(self, coordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_amount_due"

    @property
    def native_value(self) -> float | None:
        if not self.coordinator.data:
            return None
        return self.coordinator.data.get("amount_due")


class TexasGasServiceBillDueDateSensor(TexasGasServiceEntity, SensorEntity):
    """Due date of the current bill."""

    _attr_device_class = SensorDeviceClass.DATE
    _attr_icon = "mdi:calendar-clock"
    _attr_name = "Bill Due Date"

    def __init__(self, coordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_bill_due_date"

    @property
    def native_value(self) -> date | None:
        if not self.coordinator.data:
            return None
        return self.coordinator.data.get("bill_due_date")


class TexasGasServiceDebugSensor(TexasGasServiceEntity, SensorEntity):
    """Diagnostic sensor exposing the raw last poll, for troubleshooting."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:bug-outline"
    _attr_name = "Debug"
    _unrecorded_attributes = frozenset({"usage_raw"})

    def __init__(self, coordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_debug"

    @property
    def native_value(self) -> str:
        if not self.coordinator.data:
            return "no data"
        return "ok" if self.coordinator.data.get("usage_raw") else "no usage data"

    @property
    def extra_state_attributes(self) -> dict:
        # account_summary is deliberately excluded: it likely carries PII
        # (name/address) and this integration's own state attributes are
        # visible via the states API/templates to anyone with HA access.
        data = self.coordinator.data or {}
        return {
            "last_update_success": self.coordinator.last_update_success,
            "usage_raw": data.get("usage_raw"),
        }
