import json

import pytest
from test_api import GEO, Transport

from aircraft_tracker.api import NominatimClient
from aircraft_tracker.errors import StorageError


def test_cache_survives_new_client_and_separates_endpoints(tmp_path):
    path = tmp_path / "cache.json"
    first = Transport(GEO)
    box = NominatimClient("https://geo.example.test/search", cache_path=path,
                          session=first).get_bbox("Canada")
    second = Transport()
    again = NominatimClient("https://geo.example.test/search", cache_path=path,
                            session=second).get_bbox(" canada ")
    assert again == box
    assert second.sent == []
    third = Transport(GEO)
    NominatimClient("https://other.example.test/search", cache_path=path,
                    session=third).get_bbox("Canada")
    assert len(third.sent) == 1
    assert len(json.loads(path.read_text(encoding="utf-8"))) == 2


def test_network_country_lookups_are_spaced_at_least_one_second(tmp_path, monkeypatch):
    import aircraft_tracker.api as module
    times = [10.0]
    sleeps = []

    def sleep(seconds):
        sleeps.append(seconds)
        times[0] += seconds

    monkeypatch.setattr(module.time, "monotonic", lambda: times[0])
    monkeypatch.setattr(module.time, "sleep", sleep)
    monkeypatch.setattr(module, "_last_geocode", None)
    transport = Transport(GEO, GEO)
    client = NominatimClient("https://geo.example.test/search", cache_path=tmp_path / "cache.json",
                             session=transport)
    client.get_bbox("Canada")
    client.get_bbox("France")
    assert sleeps == [1.0]
    assert len(transport.sent) == 2


@pytest.mark.parametrize("content", ["null", "[]", "{", '{"bad": 5}'])
def test_broken_cache_is_not_silently_discarded(tmp_path, content):
    path = tmp_path / "cache.json"
    path.write_text(content, encoding="utf-8")
    transport = Transport(GEO)
    with pytest.raises(StorageError):
        NominatimClient("https://geo.example.test/search", cache_path=path,
                        session=transport).get_bbox("Canada")
    assert path.read_text(encoding="utf-8") == content
    assert transport.sent == []
