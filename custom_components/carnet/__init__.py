"""Carnet: the fuel, battery, Trips and Refuels of the cars Carnet records, read from its backend."""

from __future__ import annotations

from homeassistant.const import CONF_TOKEN, CONF_URL, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import CarnetApi
from .const import CONF_KEY, DEFAULT_KEY, DEFAULT_URL, DOMAIN
from .coordinator import CarnetConfigEntry, CarnetCoordinator

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: CarnetConfigEntry) -> bool:
    api = CarnetApi(
        async_get_clientsession(hass),
        entry.data.get(CONF_URL, DEFAULT_URL),
        entry.data.get(CONF_KEY, DEFAULT_KEY),
        entry.data[CONF_TOKEN],
    )
    coordinator = CarnetCoordinator(hass, entry, api)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: CarnetConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: CarnetConfigEntry, device: dr.DeviceEntry
) -> bool:
    """A car the token no longer reads, because it was deleted or is no longer shared, can be removed by hand."""
    return not any(
        domain == DOMAIN and identifier in entry.runtime_data.data for domain, identifier in device.identifiers
    )
