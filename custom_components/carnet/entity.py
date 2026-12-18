"""What every Carnet entity shares: one device per Vehicle."""

from __future__ import annotations

from collections.abc import Callable

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import CarnetCoordinator
from .model import Vehicle


class CarnetEntity(CoordinatorEntity[CarnetCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: CarnetCoordinator, vehicle: Vehicle, description: EntityDescription) -> None:
        super().__init__(coordinator)
        self.vehicle_id = vehicle.id
        self.entity_description = description
        self._attr_unique_id = f"{vehicle.id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, vehicle.id)},
            name=vehicle.title,
            manufacturer=vehicle.make,
            model=" ".join(str(p) for p in (vehicle.model, vehicle.model_year) if p) or None,
        )

    @property
    def vehicle(self) -> Vehicle | None:
        return self.coordinator.data.get(self.vehicle_id)

    @property
    def available(self) -> bool:
        # A car the token no longer reads stays, unavailable, until removed by hand.
        return super().available and self.vehicle is not None


def add_vehicles(
    coordinator: CarnetCoordinator,
    add_entities: AddEntitiesCallback,
    make: Callable[[Vehicle], list[CarnetEntity]],
) -> Callable[[], None]:
    """Adds the entities of each Vehicle now, and of any that appears later, such as a car shared with the user."""
    added: set[str] = set()

    def add() -> None:
        new = [v for i, v in coordinator.data.items() if i not in added]
        added.update(v.id for v in new)
        if new:
            add_entities([e for v in new for e in make(v)])

    add()
    return coordinator.async_add_listener(add)
