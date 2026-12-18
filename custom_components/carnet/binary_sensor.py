"""Whether each Vehicle is being driven."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import CarnetConfigEntry
from .entity import CarnetEntity, add_vehicles

PARALLEL_UPDATES = 0

DRIVING = BinarySensorEntityDescription(key="driving", translation_key="driving", device_class=BinarySensorDeviceClass.MOVING)


async def async_setup_entry(hass: HomeAssistant, entry: CarnetConfigEntry, add_entities: AddEntitiesCallback) -> None:
    coordinator = entry.runtime_data
    entry.async_on_unload(add_vehicles(coordinator, add_entities, lambda v: [CarnetDriving(coordinator, v, DRIVING)]))


class CarnetDriving(CarnetEntity, BinarySensorEntity):
    """On while a Trip is under way: the car uploads every 5 minutes while on, so it shows up within minutes."""

    @property
    def is_on(self) -> bool | None:
        vehicle = self.vehicle
        return None if vehicle is None else vehicle.driving
