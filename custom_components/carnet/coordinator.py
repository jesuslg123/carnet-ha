"""Asks Carnet every few minutes, fires an event for each Trip that ends and keeps the long-term statistics."""

from __future__ import annotations

from datetime import datetime, timezone
import logging

from homeassistant.components.recorder.models import StatisticData, StatisticMeanType, StatisticMetaData
from homeassistant.components.recorder.statistics import async_add_external_statistics
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfLength, UnitOfVolume
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import CarnetApi, CarnetAuthError, CarnetError
from .const import DOMAIN, EVENT_TRIP_ENDED, SCAN_INTERVAL
from .model import Vehicle, hours

_LOGGER = logging.getLogger(__name__)

type CarnetConfigEntry = ConfigEntry[CarnetCoordinator]

EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def statistic_id(vehicle_id: str, what: str) -> str:
    return f"{DOMAIN}:{vehicle_id.replace('-', '')}_{what}"


class CarnetCoordinator(DataUpdateCoordinator[dict[str, Vehicle]]):
    """The Vehicles the token reads, by id."""

    config_entry: CarnetConfigEntry

    def __init__(self, hass: HomeAssistant, entry: CarnetConfigEntry, api: CarnetApi) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=SCAN_INTERVAL)
        self.api = api
        # The finished Trips already announced, by Vehicle. Those found on the first update are history, not news.
        self._announced: dict[str, set[datetime]] = {}
        # What the statistics were last made from, by Vehicle; they are made again only when it changes.
        self._counted: dict[str, tuple] = {}

    async def _async_update_data(self) -> dict[str, Vehicle]:
        try:
            raw = await self.api.state()
        except CarnetAuthError as err:
            raise ConfigEntryAuthFailed("The Carnet token was revoked") from err
        except CarnetError as err:
            raise UpdateFailed(f"Carnet did not answer: {err}") from err
        vehicles = {v.id: v for v in (Vehicle.parse(r) for r in raw.get("vehicles") or [])}
        self._announce(vehicles)
        try:
            await self._count(vehicles)
        except CarnetError as err:
            # The sensors are fine without it; the next update tries again.
            _LOGGER.warning("Could not update Carnet's statistics: %s", err)
        return vehicles

    def _announce(self, vehicles: dict[str, Vehicle]) -> None:
        now = dt_util.utcnow()
        for vehicle in vehicles.values():
            finished = [t for t in vehicle.trips if not t.running(now)]
            seen = self._announced.get(vehicle.id)
            if seen is not None:
                for trip in reversed(finished):
                    if trip.started_at in seen:
                        continue
                    self.hass.bus.async_fire(
                        EVENT_TRIP_ENDED,
                        {
                            "vehicle_id": vehicle.id,
                            "vehicle": vehicle.title,
                            "started_at": trip.started_at.isoformat(),
                            "ended_at": trip.end.isoformat(),
                            "distance_km": round(trip.distance_m / 1000, 2),
                            "fuel_l": None if trip.fuel_ml is None else round(trip.fuel_ml / 1000, 2),
                            "fuel_estimated": trip.fuel_estimated,
                            "consumption_l_100km": None if trip.consumption is None else round(trip.consumption, 1),
                            "battery_start_wh": trip.battery_start_wh,
                            "battery_end_wh": trip.battery_end_wh,
                        },
                    )
            self._announced[vehicle.id] = {t.started_at for t in finished} | (seen or set())

    async def _count(self, vehicles: dict[str, Vehicle]) -> None:
        """Distance and fuel by hour, at the hour each Trip started, so Trips made while Home Assistant was off are
        still counted when they happened. Made again from the start whenever something changed, because the fuel of
        older Trips improves as the gauge drops."""
        marks = {
            v.id: (v.total_trips, v.total_distance_m, v.total_fuel_ml, tuple((t.started_at, t.fuel_ml) for t in v.trips))
            for v in vehicles.values()
        }
        changed = [i for i, mark in marks.items() if self._counted.get(i) != mark]
        if not changed:
            return
        raw = await self.api.state(since=EPOCH)
        for r in raw.get("vehicles") or []:
            if r["id"] not in changed:
                continue
            vehicle = vehicles[r["id"]]
            distance = fuel = 0.0
            distance_rows: list[StatisticData] = []
            fuel_rows: list[StatisticData] = []
            for start, metres, millilitres in hours(r):
                distance += metres / 1000
                fuel += millilitres / 1000
                distance_rows.append(StatisticData(start=start, state=metres / 1000, sum=distance))
                fuel_rows.append(StatisticData(start=start, state=millilitres / 1000, sum=fuel))
            for what, name, unit, unit_class, rows in (
                ("distance", "distance", UnitOfLength.KILOMETERS, "distance", distance_rows),
                ("fuel", "fuel", UnitOfVolume.LITERS, "volume", fuel_rows),
            ):
                if not rows:
                    continue
                async_add_external_statistics(
                    self.hass,
                    StatisticMetaData(
                        mean_type=StatisticMeanType.NONE,
                        has_sum=True,
                        name=f"{vehicle.title} {name}",
                        source=DOMAIN,
                        statistic_id=statistic_id(vehicle.id, what),
                        unit_class=unit_class,
                        unit_of_measurement=unit,
                    ),
                    rows,
                )
            self._counted[vehicle.id] = marks[vehicle.id]
