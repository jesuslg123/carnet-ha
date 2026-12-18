"""The fuel, battery, latest Trip, latest Refuel and totals of each Vehicle."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass
from homeassistant.const import PERCENTAGE, UnitOfEnergy, UnitOfLength, UnitOfTime, UnitOfVolume
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import CarnetConfigEntry
from .entity import CarnetEntity, add_vehicles
from .model import Vehicle

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class CarnetSensorDescription(SensorEntityDescription):
    value: Callable[[Vehicle, datetime], float | datetime | None]
    # Some Vehicles never have it, such as the battery of a car without one.
    exists: Callable[[Vehicle], bool] = lambda _: True


def _litres(ml: float | None) -> float | None:
    return None if ml is None else round(ml / 1000, 2)


def _km(m: float | None) -> float | None:
    return None if m is None else round(m / 1000, 2)


def _trip(value: Callable) -> Callable[[Vehicle, datetime], float | datetime | None]:
    def read(vehicle: Vehicle, now: datetime) -> float | datetime | None:
        trip = vehicle.last_trip(now)
        return None if trip is None else value(trip, now)

    return read


SENSORS: tuple[CarnetSensorDescription, ...] = (
    CarnetSensorDescription(
        key="fuel",
        translation_key="fuel",
        device_class=SensorDeviceClass.VOLUME_STORAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfVolume.LITERS,
        suggested_display_precision=1,
        value=lambda v, _: _litres(v.fuel_ml),
    ),
    CarnetSensorDescription(
        key="fuel_percent",
        translation_key="fuel_percent",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
        value=lambda v, _: v.fuel_percent,
        exists=lambda v: bool(v.fuel_capacity_ml),
    ),
    CarnetSensorDescription(
        key="fuel_read_at",
        translation_key="fuel_read_at",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=lambda v, _: v.fuel_at,
        entity_registry_enabled_default=False,
    ),
    CarnetSensorDescription(
        key="battery",
        translation_key="battery",
        device_class=SensorDeviceClass.ENERGY_STORAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
        suggested_display_precision=0,
        value=lambda v, _: v.battery_wh,
        exists=lambda v: v.battery_wh is not None,
    ),
    CarnetSensorDescription(
        key="last_trip_distance",
        translation_key="last_trip_distance",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        suggested_display_precision=1,
        value=_trip(lambda t, _: _km(t.distance_m)),
    ),
    CarnetSensorDescription(
        key="last_trip_fuel",
        translation_key="last_trip_fuel",
        device_class=SensorDeviceClass.VOLUME,
        native_unit_of_measurement=UnitOfVolume.LITERS,
        suggested_display_precision=1,
        value=_trip(lambda t, _: _litres(t.fuel_ml)),
    ),
    CarnetSensorDescription(
        key="last_trip_consumption",
        translation_key="last_trip_consumption",
        native_unit_of_measurement="L/100 km",
        suggested_display_precision=1,
        value=_trip(lambda t, _: None if t.consumption is None else round(t.consumption, 2)),
    ),
    CarnetSensorDescription(
        key="last_trip_duration",
        translation_key="last_trip_duration",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        suggested_display_precision=0,
        value=_trip(lambda t, now: None if (d := t.duration(now)) is None else round(d.total_seconds() / 60, 1)),
    ),
    CarnetSensorDescription(
        key="last_trip_end",
        translation_key="last_trip_end",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=_trip(lambda t, _: t.end),
    ),
    CarnetSensorDescription(
        key="last_refuel",
        translation_key="last_refuel",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=lambda v, _: v.refuel and v.refuel.at,
    ),
    CarnetSensorDescription(
        key="last_refuel_added",
        translation_key="last_refuel_added",
        device_class=SensorDeviceClass.VOLUME,
        native_unit_of_measurement=UnitOfVolume.LITERS,
        suggested_display_precision=1,
        value=lambda v, _: v.refuel and _litres(v.refuel.added_ml),
    ),
    CarnetSensorDescription(
        key="distance_since_refuel",
        translation_key="distance_since_refuel",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        suggested_display_precision=1,
        value=lambda v, _: v.refuel and _km(v.refuel.distance_since_m),
    ),
    # Grow with every Trip, so Home Assistant's statistics give each day's and month's distance and fuel.
    CarnetSensorDescription(
        key="total_distance",
        translation_key="total_distance",
        device_class=SensorDeviceClass.DISTANCE,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        suggested_display_precision=0,
        value=lambda v, _: _km(v.total_distance_m),
    ),
    CarnetSensorDescription(
        key="total_fuel",
        translation_key="total_fuel",
        device_class=SensorDeviceClass.VOLUME,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfVolume.LITERS,
        suggested_display_precision=0,
        value=lambda v, _: _litres(v.total_fuel_ml),
    ),
)


async def async_setup_entry(hass: HomeAssistant, entry: CarnetConfigEntry, add_entities: AddEntitiesCallback) -> None:
    coordinator = entry.runtime_data
    entry.async_on_unload(
        add_vehicles(
            coordinator,
            add_entities,
            lambda v: [CarnetSensor(coordinator, v, d) for d in SENSORS if d.exists(v)],
        )
    )


class CarnetSensor(CarnetEntity, SensorEntity):
    entity_description: CarnetSensorDescription

    @property
    def native_value(self) -> float | datetime | None:
        vehicle = self.vehicle
        return None if vehicle is None else self.entity_description.value(vehicle, dt_util.utcnow())
