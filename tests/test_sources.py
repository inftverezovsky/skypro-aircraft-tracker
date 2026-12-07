import json

import pytest
from test_api import GEO, STATE, Transport

from aircraft_tracker.api import AeroplanesAPI, OpenSkyClient
from aircraft_tracker.errors import APIError, StorageError
from aircraft_tracker.models import Aeroplane
from aircraft_tracker.sources import SavedCountryLocator, SnapshotAPI


def test_saved_bbox_is_bound_to_country_and_uses_actual_states_client(tmp_path):
    path = tmp_path / "country.json"
    path.write_text(json.dumps(GEO), encoding="utf-8")
    transport = Transport({"time": 100, "states": [STATE]})
    locator = SavedCountryLocator(path)
    api = AeroplanesAPI(locator, OpenSkyClient(session=transport))
    assert api.get_coordinates("Canada").south == 41.6765597
    planes = Aeroplane.cast_to_object_list(api.get_aeroplanes("Canada"))
    assert planes[0].callsign == "SYNTH1"
    assert len(transport.sent) == 1
    with pytest.raises(ValueError, match="country"):
        api.get_aeroplanes("Spain")
    assert len(transport.sent) == 1


def test_offline_snapshot_is_parsed_without_network(tmp_path):
    path = tmp_path / "snapshot.json"
    path.write_text(json.dumps({"time": 100, "states": [STATE]}), encoding="utf-8")
    api = SnapshotAPI(path)
    assert len(Aeroplane.cast_to_object_list(api.get_aeroplanes("Canada"))) == 1
    with pytest.raises(ValueError, match="bounding box"):
        api.get_coordinates("Canada")


@pytest.mark.parametrize("content", ["null", "{}", "broken", '{"states": {}}'])
def test_bad_snapshot_raises_without_faking_an_empty_success(tmp_path, content):
    path = tmp_path / "snapshot.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises((APIError, StorageError)):
        SnapshotAPI(path).get_aeroplanes("Canada")
