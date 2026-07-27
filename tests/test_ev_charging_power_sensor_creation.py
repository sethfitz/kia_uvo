"""Tests for EV charging-power sensor creation gating.

``ev_charging_power`` is only reported while the vehicle is actively charging,
so gating creation on the value means a config-entry reload taken while the car
is unplugged — the usual state — yields no entity. Setup does not re-run, so it
stays gone until the next reload, with HA serving a ``restored`` placeholder
that the UI renders as "no longer being provided" (indistinguishable from a
release removing the sensor). Same shape as ``car_battery_percentage`` in #1803.

Creation falls back to the drivetrain, which is stable across charge state:
electrified vehicles can always charge, ICE/HEV never do. The value gate is
kept as an ``or`` because ``engine_type`` is not populated on every backend
(``KiaUvoApiCA`` can leave it None), so this is strictly additive — it never
creates fewer entities than before.
"""

from unittest.mock import MagicMock

from hyundai_kia_connect_api import Vehicle
from hyundai_kia_connect_api.const import ENGINE_TYPES

from custom_components.kia_uvo import sensor as sensor_platform
from custom_components.kia_uvo.const import DOMAIN


def _vehicle(engine_type=None, charging_power=None) -> Vehicle:
    vehicle = Vehicle(id="v1", name="test", model="test")
    vehicle.engine_type = engine_type
    vehicle.ev_charging_power = charging_power
    return vehicle


async def _created_keys(vehicle: Vehicle) -> list[str]:
    """Run the real async_setup_entry and return the created sensor keys."""
    coordinator = MagicMock()
    coordinator.vehicle_manager.vehicles = {"v1": vehicle}
    hass = MagicMock()
    config_entry = MagicMock()
    config_entry.unique_id = "uid"
    hass.data = {DOMAIN: {"uid": coordinator}}
    created = []
    await sensor_platform.async_setup_entry(hass, config_entry, created.extend)
    return [
        entity.entity_description.key
        for entity in created
        if getattr(entity, "entity_description", None) is not None
    ]


async def test_ev_unplugged_still_creates_sensor() -> None:
    """The regression: a BEV reporting no charging power still gets the sensor.

    This is the reload-while-unplugged case. Before the fix the entity was not
    created and HA reported it as no longer provided.
    """
    vehicle = _vehicle(engine_type=ENGINE_TYPES.EV, charging_power=None)
    assert "ev_charging_power" in await _created_keys(vehicle)


async def test_phev_unplugged_still_creates_sensor() -> None:
    """PHEVs charge too, so they get the same treatment as BEVs."""
    vehicle = _vehicle(engine_type=ENGINE_TYPES.PHEV, charging_power=None)
    assert "ev_charging_power" in await _created_keys(vehicle)


async def test_ice_creates_no_sensor() -> None:
    """An ICE vehicle can never charge — no entity, before or after."""
    vehicle = _vehicle(engine_type=ENGINE_TYPES.ICE, charging_power=None)
    assert "ev_charging_power" not in await _created_keys(vehicle)


async def test_unknown_engine_type_with_value_still_creates_sensor() -> None:
    """Backward compatibility for backends that leave engine_type unset.

    ``KiaUvoApiCA`` can leave ``engine_type`` None. The value gate is retained
    as an ``or`` precisely so those vehicles keep the sensor they have today —
    without it this change would create *fewer* entities than before.
    """
    vehicle = _vehicle(engine_type=None, charging_power=7.2)
    assert "ev_charging_power" in await _created_keys(vehicle)


async def test_unknown_engine_type_without_value_creates_no_sensor() -> None:
    """Unchanged from current behaviour: nothing to go on, so nothing created."""
    vehicle = _vehicle(engine_type=None, charging_power=None)
    assert "ev_charging_power" not in await _created_keys(vehicle)
