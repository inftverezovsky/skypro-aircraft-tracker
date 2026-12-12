from unittest.mock import Mock, patch

import pytest

from aircraft_tracker.api import API, AeroplanesAPI
from aircraft_tracker.errors import APIError

BOUNDS = (27, 44, -19, 5)


def test_abstract_api():
    with pytest.raises(TypeError):
        API()


@pytest.mark.parametrize("box", [[0, 95, 10, 20], [10, 1, 0, 1], [1, 2, 0, 200],
                                 [1, 2, 5, 5], "1203", [False, 1, 2, 3], None])
@patch("requests.get")
def test_invalid_coordinates(get, box):
    get.return_value.status_code = 200
    get.return_value.json.return_value = [{"boundingbox": box, "addresstype": "country"}]
    with pytest.raises(APIError):
        AeroplanesAPI().get_coordinates("Spain")


@patch("requests.get")
def test_reject_city(get):
    get.return_value.status_code = 200
    get.return_value.json.return_value = [{"boundingbox": list(BOUNDS), "addresstype": "city"}]
    with pytest.raises(APIError):
        AeroplanesAPI().get_coordinates("Madrid")


@pytest.mark.parametrize("status", [403, 429, 503])
@patch("requests.get")
def test_http_errors(get, status):
    get.return_value = Mock(status_code=status)
    with pytest.raises(APIError, match="OpenSky"):
        AeroplanesAPI().get_aeroplanes(BOUNDS)
    get.return_value.json.assert_not_called()
    assert get.call_count == 1


@patch("requests.get")
def test_broken_json_or_state(get):
    get.return_value.status_code = 200
    get.return_value.json.side_effect = [ValueError(), {"states": [["abc001"]]}]
    for _ in range(2):
        with pytest.raises(APIError, match="OpenSky"):
            AeroplanesAPI().get_aeroplanes(BOUNDS)
