"""The rules the web app applies, checked without Home Assistant: python3 -m pytest tests"""

from datetime import datetime, timedelta, timezone
import importlib.util
from pathlib import Path
import sys

# Loaded on its own, so the package's Home Assistant imports are not needed.
_spec = importlib.util.spec_from_file_location("carnet_model", Path(__file__).parents[1] / "custom_components/carnet/model.py")
model = importlib.util.module_from_spec(_spec)
sys.modules["carnet_model"] = model
_spec.loader.exec_module(model)

H = 3600000
NOW = datetime(2026, 12, 18, 12, tzinfo=timezone.utc)


def trip(hour, minutes=30, km=10.0, fuel_ml=1000, estimated=False, previous=None, ended=True):
    start = int(datetime(2026, 12, 18, tzinfo=timezone.utc).timestamp() * 1000) + hour * H
    end = start + minutes * 60000
    return {"started_at": start, "ended_at": end if ended else None, "last_on_at": end, "distance_m": km * 1000,
            "fuel_ml": fuel_ml, "fuel_estimated": estimated, "battery_start_wh": 500 + hour, "battery_end_wh": 600 + hour,
            "previous_at": None if previous is None else start - (hour - previous) * H}


def vehicle(trips, **extra):
    return model.Vehicle.parse({"id": "v", "make": "Renault", "model": "Captur", "model_year": 2023,
                                "trips": trips, **extra})


def test_merged_trips_become_one():
    # Newest first, as the backend sends them: hour 3 continues hour 1, hour 5 stands alone.
    v = vehicle([trip(5), trip(3, previous=1, fuel_ml=None), trip(1)])
    trips = model.merged(v.trips)
    assert [t.parts for t in trips] == [1, 2]
    joined = trips[1]
    assert joined.distance_m == 20000
    assert joined.fuel_ml == 1000
    assert joined.battery_start_wh == 501 and joined.battery_end_wh == 603
    assert joined.stopped == timedelta(hours=1, minutes=30)
    assert joined.duration(NOW) == timedelta(hours=1)


def test_a_merge_with_a_trip_not_listed_is_ignored():
    trips = model.merged(vehicle([trip(3, previous=2), trip(1)]).trips)
    assert [t.parts for t in trips] == [1, 1]


def test_consumption_needs_enough_distance():
    assert model.Trip.parse(trip(1, km=4, fuel_ml=1000)).consumption is None
    assert round(model.Trip.parse(trip(1, km=20, fuel_ml=1000)).consumption, 2) == 5.0
    # A share of the litres means something over a shorter Trip.
    assert round(model.Trip.parse(trip(1, km=2, fuel_ml=100, estimated=True)).consumption, 2) == 5.0
    assert model.Trip.parse(trip(1, km=20, fuel_ml=0)).consumption is None


def test_last_trip_skips_the_one_under_way():
    v = vehicle([trip(11, minutes=50, ended=False), trip(3), trip(1)])
    assert v.last_trip(NOW).started_at.hour == 3
    # Once quiet for 15 minutes, a Trip the car never closed is over.
    assert v.last_trip(NOW + timedelta(minutes=30)).started_at.hour == 11


def test_title_and_fuel_percent():
    assert vehicle([]).title == "Renault Captur 2023"
    assert vehicle([], name="Casa").title == "Casa"
    full = vehicle([], fuel={"ml": 24000, "at": 0}, fuel_capacity_ml=48000)
    assert full.fuel_percent == 50
    assert vehicle([], fuel={"ml": 24000, "at": 0}).fuel_percent is None
