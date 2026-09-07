"""Shared entity base for Texas Gas Service."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, PORTAL_ROOT_URL


class TexasGasServiceEntity(CoordinatorEntity):
    """Shared device grouping for all Texas Gas Service entities."""

    _attr_has_entity_name = True

    def __init__(self, coordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._entry = entry

    @property
    def device_info(self) -> DeviceInfo:
        meter_sn = (self.coordinator.data or {}).get("meter_serial_number")
        return DeviceInfo(
            identifiers={(DOMAIN, self._entry.entry_id)},
            name=f"Gas Meter {meter_sn}" if meter_sn else "Gas Meter",
            manufacturer="Texas Gas Service",
            configuration_url=PORTAL_ROOT_URL,
        )
