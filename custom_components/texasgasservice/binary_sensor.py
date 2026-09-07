"""Binary sensor platform for Texas Gas Service."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import TexasGasServiceConfigEntry
from .entity import TexasGasServiceEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: TexasGasServiceConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        [
            TexasGasServiceAutopayEnabledSensor(coordinator, entry),
            TexasGasServicePaymentArrangementActiveSensor(coordinator, entry),
        ]
    )


class TexasGasServiceAutopayEnabledSensor(TexasGasServiceEntity, BinarySensorEntity):
    """Whether automatic bank draft or credit card autopay is enrolled."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:credit-card-sync-outline"
    _attr_name = "Autopay Enabled"

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_autopay_enabled"

    @property
    def is_on(self) -> bool | None:
        if not self.coordinator.data:
            return None
        return self.coordinator.data.get("autopay_enabled")


class TexasGasServicePaymentArrangementActiveSensor(TexasGasServiceEntity, BinarySensorEntity):
    """Whether the account currently has an active payment arrangement."""

    _attr_icon = "mdi:handshake-outline"
    _attr_name = "Payment Arrangement Active"

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_payment_arrangement_active"

    @property
    def is_on(self) -> bool | None:
        if not self.coordinator.data:
            return None
        return self.coordinator.data.get("payment_arrangement_active")
