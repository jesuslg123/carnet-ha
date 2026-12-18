# Carnet for Home Assistant

Shows in Home Assistant the cars that Carnet, an Android Automotive app, records: the fuel left, the battery, whether the car is being driven, the latest Trip and Refuel, and the distance and fuel by hour in the long-term statistics.

Home Assistant reads from Carnet's backend every 5 minutes. The car never talks to Home Assistant, and Home Assistant does not need to be reachable from the internet. Carnet never collects your location, so it cannot appear here either.

## Install

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=jesuslg123&repository=carnet-ha&category=integration)

1. Press the button above, or in HACS open the menu, choose **Custom repositories** and add this repository as an **Integration**.
2. Install **Carnet** and restart Home Assistant.
3. In Carnet's web app, open the account menu (your initial, top right), choose **Home Assistant** and make a token. It reads every car you can see there, owned or shared with you, unless you pick some.
4. Press the button below, or go to **Settings → Devices & services → Add integration → Carnet**, and paste the token.

   [![Open your Home Assistant instance and start setting up Carnet.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=carnet)

A token can only read. Revoke it in the web app whenever you like; Home Assistant then asks for a new one of the same account.

## What you get

One device per car, named as in the web app. A car shared with you later, or a new one, appears by itself.

| Entity | Meaning |
|---|---|
| Driving | On while a Trip is under way. The car uploads every 5 minutes, so it shows up within minutes. |
| Fuel in tank, Tank level | Litres left, and the share of the tank when its size is known. Whole litres: the car reports no decimals. |
| Hybrid battery | The hybrid battery at the end of the latest Trip, in Wh as the car reports it. |
| Last trip distance, fuel, consumption, duration, end | The latest finished Trip, merged as in the web app. Consumption is only given over enough distance to mean something. |
| Last refuel, Last refuel added, Distance since refuel | When it was, the litres added, and the kilometres since: a Trip that spans the refuel counts only from there on. |
| Recorded distance, Recorded fuel used | What the car itself has recorded since it started uploading, with the whole litres of its gauge. Trips imported from elsewhere are left out. They only grow, so Home Assistant's statistics give each day's and month's totals. |

### Event

`carnet_trip_ended` fires once for each Trip that ends while Home Assistant runs, with `vehicle_id`, `vehicle`, `started_at`, `ended_at`, `distance_km`, `fuel_l`, `fuel_estimated`, `consumption_l_100km`, `battery_start_wh` and `battery_end_wh`.

```yaml
automation:
  - triggers:
      - trigger: event
        event_type: carnet_trip_ended
    actions:
      - action: notify.notify
        data:
          message: "{{ trigger.event.data.vehicle }}: {{ trigger.event.data.distance_km }} km"
```

### Statistics

`carnet:<car>_distance` (km) and `carnet:<car>_fuel` (L) hold the distance and fuel of every hour, at the hour each Trip started, including Trips made while Home Assistant was off. Use them in a **Statistic** or **Statistics graph** card to see each day, week or month.

## Development

`python3 -m pytest tests` checks the rules shared with the web app without Home Assistant. Under **Advanced** in the setup form you can point the integration at another backend, such as a local one.

Tested with Home Assistant 2026.12.
