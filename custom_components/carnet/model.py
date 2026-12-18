"""What the backend sends, as Python objects, and the same rules the web app applies to it.

No Home Assistant imports here, so it can be tested on its own.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from typing import Any

# The car reports every 5 minutes while it is on, so a Trip quiet for longer than this is over (as in the web app).
QUIET = timedelta(minutes=15)


def at(ms: int | None) -> datetime | None:
    """Epoch milliseconds, as the backend sends times."""
    return None if ms is None else datetime.fromtimestamp(ms / 1000, tz=timezone.utc)


@dataclass(frozen=True)
class Trip:
    started_at: datetime
    ended_at: datetime | None
    last_on_at: datetime
    distance_m: float
    fuel_ml: float | None
    # True when fuel_ml is the Trip's share of the litres; False when it is the car's whole litres.
    fuel_estimated: bool
    battery_start_wh: float | None
    battery_end_wh: float | None
    # The start of the Trip the owner merged this one with.
    previous_at: datetime | None
    # Merged Trips: how many, and how long the car stood between them.
    parts: int = 1
    stopped: timedelta = timedelta(0)

    @classmethod
    def parse(cls, raw: dict[str, Any]) -> Trip:
        return cls(
            started_at=at(raw["started_at"]),
            ended_at=at(raw.get("ended_at")),
            last_on_at=at(raw["last_on_at"]),
            distance_m=raw.get("distance_m") or 0,
            fuel_ml=raw.get("fuel_ml"),
            fuel_estimated=bool(raw.get("fuel_estimated")),
            battery_start_wh=raw.get("battery_start_wh"),
            battery_end_wh=raw.get("battery_end_wh"),
            previous_at=at(raw.get("previous_at")),
        )

    @property
    def end(self) -> datetime:
        return self.ended_at or self.last_on_at

    def running(self, now: datetime) -> bool:
        return self.ended_at is None and now - self.last_on_at < QUIET

    def duration(self, now: datetime) -> timedelta | None:
        """Time driven, without the stops between merged Trips; None while under way."""
        return None if self.running(now) else self.end - self.started_at - self.stopped

    @property
    def consumption(self) -> float | None:
        """L/100 km. Whole litres mean nothing over a short Trip; a share of them does, if only as a guide."""
        at_least_m = 1000 if self.fuel_estimated else 5000
        if not self.fuel_ml or self.fuel_ml <= 0 or self.distance_m < at_least_m:
            return None
        return (self.fuel_ml / 1000) / (self.distance_m / 100000)


def merged(trips: list[Trip]) -> list[Trip]:
    """Trips the owner merged, as the one they were. Newest first in and out, as the backend sends them."""
    groups: list[list[Trip]] = []
    for trip in reversed(trips):
        if groups and trip.previous_at is not None and trip.previous_at == groups[-1][-1].started_at:
            groups[-1].append(trip)
        else:
            groups.append([trip])
    out = []
    for parts in reversed(groups):
        if len(parts) == 1:
            out.append(parts[0])
            continue
        first, last = parts[0], parts[-1]
        fuels = [p.fuel_ml for p in parts if p.fuel_ml is not None]
        out.append(
            replace(
                last,
                started_at=first.started_at,
                battery_start_wh=first.battery_start_wh,
                distance_m=sum(p.distance_m for p in parts),
                fuel_ml=sum(fuels) if fuels else None,
                fuel_estimated=any(p.fuel_estimated for p in parts),
                parts=len(parts),
                stopped=sum((max(timedelta(0), b.started_at - a.end) for a, b in zip(parts, parts[1:])), timedelta(0)),
            )
        )
    return out


@dataclass(frozen=True)
class Refuel:
    at: datetime
    before_ml: float
    after_ml: float
    distance_since_m: float

    @property
    def added_ml(self) -> float:
        return self.after_ml - self.before_ml


@dataclass(frozen=True)
class Vehicle:
    id: str
    name: str
    make: str | None
    model: str | None
    model_year: int | None
    owned: bool
    unlinked: bool
    fuel_capacity_ml: float | None
    fuel_ml: float | None
    fuel_at: datetime | None
    battery_wh: float | None
    battery_at: datetime | None
    driving: bool
    # Newest first, as sent: each Trip the car recorded.
    trips: list[Trip] = field(default_factory=list)
    refuel: Refuel | None = None
    total_trips: int = 0
    total_distance_m: float = 0
    total_fuel_ml: float = 0

    @classmethod
    def parse(cls, raw: dict[str, Any]) -> Vehicle:
        fuel = raw.get("fuel") or {}
        battery = raw.get("battery") or {}
        refuel = raw.get("refuel")
        totals = raw.get("totals") or {}
        return cls(
            id=raw["id"],
            name=raw.get("name") or "",
            make=raw.get("make"),
            model=raw.get("model"),
            model_year=raw.get("model_year"),
            owned=bool(raw.get("owned")),
            unlinked=raw.get("unlinked_at") is not None,
            fuel_capacity_ml=raw.get("fuel_capacity_ml"),
            fuel_ml=fuel.get("ml"),
            fuel_at=at(fuel.get("at")),
            battery_wh=battery.get("wh"),
            battery_at=at(battery.get("at")),
            driving=bool(raw.get("driving")),
            trips=[Trip.parse(t) for t in raw.get("trips") or []],
            refuel=None
            if not refuel
            else Refuel(at(refuel["at"]), refuel["before_ml"], refuel["after_ml"], refuel.get("distance_since_m") or 0),
            total_trips=totals.get("trips") or 0,
            total_distance_m=totals.get("distance_m") or 0,
            total_fuel_ml=totals.get("fuel_ml") or 0,
        )

    @property
    def title(self) -> str:
        """As the web app names it."""
        return self.name or " ".join(str(p) for p in (self.make, self.model, self.model_year) if p) or "Car"

    @property
    def fuel_percent(self) -> float | None:
        if self.fuel_ml is None or not self.fuel_capacity_ml:
            return None
        return round(max(0.0, min(100.0, self.fuel_ml / self.fuel_capacity_ml * 100)), 1)

    def last_trip(self, now: datetime) -> Trip | None:
        """The latest finished Trip, merged with the ones the owner joined to it."""
        return next((t for t in merged(self.trips) if not t.running(now)), None)


def hours(raw: dict[str, Any]) -> list[tuple[datetime, float, float]]:
    """The distance (m) and fuel (mL) of each hour, oldest first."""
    return [(at(h["at"]), h.get("distance_m") or 0, h.get("fuel_ml") or 0) for h in raw.get("hours") or []]
