<!-- Proposed body for the UPSTREAM PR to Hyundai-Kia-Connect/kia_uvo.
     Comment on any line. This file lives only on the review branch and never reaches upstream. -->

## Problem

`ev_charging_power` is only reported while the vehicle is actively charging. `async_setup_entry` evaluates its creation gate once:

```python
create = getattr(vehicle, description.key, None) is not None
```

so a config-entry reload that lands while the car is unplugged yields no entity. Setup does not re-run, so the sensor stays missing until the next reload. Home Assistant keeps the registry row and serves a `restored` placeholder, which the UI renders as "no longer being provided" — from outside, indistinguishable from a release having removed the sensor. That is exactly how I reported it before tracing it here.

Confirmed on a 2025 Ioniq 5 (Hyundai USA path): parked and unplugged, `vehicle.ev_charging_power` is `None`, so any reload taken in that state drops the entity.

## Approach

This is the same shape as [#1803](https://github.com/Hyundai-Kia-Connect/kia_uvo/issues/1803) (`car_battery_percentage`) and the v3.6.0 `_air_temperature` fix — a transient value used as a capability signal.

Unlike those, it cannot become an unconditional `create = True`: charging power is meaningless on ICE/HEV, and an always-`unknown` sensor on those vehicles would be a regression of its own. So creation falls back to the **drivetrain**, which is stable across charge state — electrified vehicles can always charge, ICE/HEV never do.

The existing value check is kept as an `or` rather than replaced. `engine_type` is not populated on every backend (`KiaUvoApiCA` can leave it `None`), so gating on the drivetrain alone would create *fewer* entities than today. As written the change is strictly additive.

## What is deliberately not included

`ev_charging_current` is left alone. It is assigned only in `ApiImplType1` (the CCS2 path) and never by either USA implementation, so gating it on the drivetrain would hand every USA user a sensor that is permanently `unknown`. That is a different problem and does not belong in this fix.

## Tests

`tests/test_ev_charging_power_sensor_creation.py`, modelled on the existing `test_tire_sensor_creation.py`:

- BEV and PHEV reporting no charging power → sensor created (**these two fail on `master`**)
- ICE → no sensor, before and after
- `engine_type` unset but a value present → sensor created (the backward-compatibility guard)
- `engine_type` unset and no value → no sensor, unchanged from today

Full suite: 38 passed. `ruff check`, `ruff format --check`, and `codespell` all clean with the versions pinned in `.pre-commit-config.yaml`.

