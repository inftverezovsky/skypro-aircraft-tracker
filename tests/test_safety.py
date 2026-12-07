import json

import pytest
from test_api import STATE, Transport

from aircraft_tracker.api import BoundingBox, NominatimClient, OpenSkyClient
from aircraft_tracker.cli import user_interaction
from aircraft_tracker.errors import APIError, ConfigurationError, StorageError
from aircraft_tracker.models import Aeroplane
from aircraft_tracker.query import select_aircraft
from aircraft_tracker.storage import JSONSaver


@pytest.mark.parametrize("payload", [
    {}, [], {"states": {}},
    {"time": 100, "states": [[1, 2]]}, {"time": True, "states": []},
    {"time": -1, "states": []}])
def test_opensky_validates_its_envelope_before_success(payload):
    transport = Transport(payload)
    with pytest.raises(APIError):
        OpenSkyClient(session=transport).get_states(BoundingBox(1, 2, 3, 4))
    assert len(transport.sent) == 1


def test_duplicate_existing_identities_are_not_silently_discarded(tmp_path):
    path = tmp_path / "saved.json"
    saver = JSONSaver(path)
    plane = Aeroplane("DEMO1", "Canada", 0, 0, icao24="abc001")
    saver.add_aeroplane(plane)
    data = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps(data + data), encoding="utf-8")
    before = path.read_bytes()
    with pytest.raises(StorageError):
        saver.add_aeroplane(plane)
    assert path.read_bytes() == before


@pytest.mark.parametrize("criteria", [dict(minimum=20, maximum=1), dict(minimum=float('nan')),
                                      dict(maximum=True), dict(countries="Canada")])
def test_bad_programmatic_filters_are_rejected(criteria):
    with pytest.raises(ValueError):
        select_aircraft([], **criteria)


def test_corrupt_storage_is_checked_before_network_request(tmp_path):
    path = tmp_path / "saved.json"
    path.write_text("null", encoding="utf-8")
    called = []

    class Source:
        def get_aeroplanes(self, country):
            called.append(country)
            return {"time": 100, "states": [STATE]}

    with pytest.raises(StorageError):
        user_interaction(Source(), JSONSaver(path), country="Canada", top_n=1,
                         registrations="", altitude_range="")
    assert called == []
    assert path.read_text(encoding="utf-8") == "null"


@pytest.mark.parametrize("endpoint", [
    "https://nominatim%2eopenstreetmap.org/search",
    "https://nominatim.openstreetmap.org\\@example.test/search",
    "https://geo.example.test\n/search",
])
def test_encoded_or_ambiguous_endpoint_hosts_are_not_admitted(endpoint):
    with pytest.raises(ConfigurationError):
        NominatimClient(endpoint, session=Transport())


def test_opensky_override_cannot_send_to_public_nominatim():
    with pytest.raises(ConfigurationError):
        OpenSkyClient("https://nominatim.openstreetmap.org/search", session=Transport())
