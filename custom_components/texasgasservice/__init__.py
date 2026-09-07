"""Integration setup for Texas Gas Service."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_BILLING_ACCOUNT_NUMBER, CONF_TOKEN
from .coordinator import TexasGasServiceCoordinator

PLATFORMS = ["sensor", "binary_sensor"]

type TexasGasServiceConfigEntry = ConfigEntry[TexasGasServiceCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: TexasGasServiceConfigEntry) -> bool:
    coordinator = TexasGasServiceCoordinator(
        hass, entry.entry_id, entry.data[CONF_TOKEN], entry.data[CONF_BILLING_ACCOUNT_NUMBER]
    )
    await coordinator.async_load()
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: TexasGasServiceConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
