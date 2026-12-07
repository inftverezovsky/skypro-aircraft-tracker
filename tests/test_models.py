import math

import pytest

from aircraft_tracker.models import Aeroplane


def state(icao="abc001", callsign="DEMO1 ", country="United States", altitude=10203.18,
          speed=268.79, geo=10500, ground=False):
    """Synthetic state, not an actual observation."""
    return [icao, callsign, country, 100, 100, -90.0, 50.0, altitude, ground,
            speed, 180, 0, None, geo, None, False, 0]


def test_cast_state_vectors_preserves_units_nulls_and_ground_zero():
    planes = Aeroplane.cast_to_object_list({"time": 100, "states": [
        state(), state("abc002", "GROUND", "Canada", 0, 0, 2, True),
        state("abc003", None, "Canada", None, None, 123),
    ]})
    assert len(planes) == 3
    assert (planes[0].callsign, planes[0].origin_country, planes[0].velocity,
            planes[0].altitude, planes[0].icao24) == (
                "DEMO1", "United States", 268.79, 10203.18, "abc001")
    assert (planes[1].altitude, planes[1].velocity, planes[1].on_ground) == (0, 0, True)
    assert planes[2].velocity is None
    assert planes[2].altitude is None
    assert planes[2].geo_altitude == 123
    assert planes[2].callsign is None


@pytest.mark.parametrize("field,value", [
    ("velocity", -1), ("velocity", True), ("velocity", "12"),
    ("velocity", math.nan), ("altitude", math.inf), ("altitude", False),
    ("origin_country", "  "), ("origin_country", None),
    ("callsign", 12), ("icao24", "bad-id"), ("on_ground", 1),
])
def test_invalid_attributes_are_rejected(field, value):
    values = dict(callsign="DEMO1", origin_country="Canada", velocity=0,
                  altitude=-50, icao24="abc001", on_ground=True)
    values[field] = value
    with pytest.raises(ValueError):
        Aeroplane(**values)


def test_public_attributes_are_readonly_and_negative_altitude_is_real():
    plane = Aeroplane("UAL1621", "United States", 268.79, -10)
    assert plane.altitude == -10
    with pytest.raises(AttributeError):
        plane.velocity = 100


@pytest.mark.parametrize("payload", [
    {}, None, [], {"states": {}}, {"states": [[1, 2]]}, {"states": ["not a vector"]}])
def test_invalid_response_is_a_clear_value_error(payload):
    with pytest.raises(ValueError, match="state|response"):
        Aeroplane.cast_to_object_list(payload)


def test_states_null_means_no_observations():
    assert Aeroplane.cast_to_object_list({"time": 100, "states": None}) == []


def test_aircraft_compare_independently_by_speed_and_altitude():
    high = Aeroplane("HIGH", "Canada", 100, 10000)
    fast = Aeroplane("FAST", "Canada", 300, 1000)
    assert high.compare_altitude(fast) == 1
    assert high.compare_speed(fast) == -1
    assert high > fast and fast < high and high >= high and fast <= high
    assert high.compare_speed(high) == 0
    assert high.compare_altitude(high) == 0
    unknown = Aeroplane(None, "Canada", None, None)
    with pytest.raises(ValueError, match="unknown"):
        high.compare_speed(unknown)
    with pytest.raises(ValueError, match="unknown"):
        unknown.compare_altitude(high)
    with pytest.raises(TypeError):
        high.compare_speed(1)
    with pytest.raises(TypeError):
        high < 1
