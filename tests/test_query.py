import pytest

from aircraft_tracker.models import Aeroplane
from aircraft_tracker.query import parse_altitude_range, select_aircraft


def test_registration_filter_then_inclusive_range_then_descending_top():
    planes = [Aeroplane("LOW", "United States", 0, -50),
              Aeroplane("ZERO", "United States", 0, 0),
              Aeroplane("TOP", "United States", 200, 15000),
              Aeroplane("FOREIGN", "Canada", 200, 20000),
              Aeroplane("UNKNOWN", "United States", None, None)]
    result = select_aircraft(planes, countries=[" united states "], minimum=-50,
                             maximum=15000, top_n=2)
    assert [p.callsign for p in result] == ["TOP", "ZERO"]
    assert [p.callsign for p in select_aircraft(planes, top_n=10)] == [
        "FOREIGN", "TOP", "ZERO", "LOW"]
    assert [p.callsign for p in planes][:2] == ["LOW", "ZERO"]


@pytest.mark.parametrize("n", [0, -1, True, 1.5, "2"])
def test_top_requires_a_positive_integer(n):
    with pytest.raises(ValueError):
        select_aircraft([], top_n=n)


@pytest.mark.parametrize("text,expected", [
    ("", (None, None)),
    ("-50 - 15000", (-50, 15000)), ("0 - 0", (0, 0)), ("-100--50", (-100, -50)),
    ("100.5 - 200", (100.5, 200))])
def test_parse_meter_range(text, expected):
    assert parse_altitude_range(text) == expected


@pytest.mark.parametrize("text", ["nan - 5", "100 - 1", "abc", "1,2", "inf - 7"])
def test_bad_range_is_a_value_error(text):
    with pytest.raises(ValueError):
        parse_altitude_range(text)
