import json
import os

import pytest

from aircraft_tracker.errors import StorageError
from aircraft_tracker.models import Aeroplane
from aircraft_tracker.storage import AircraftStorage, JSONSaver


def plane(callsign="DEMO1", icao="abc001", altitude=10000, country="Canada"):
    return Aeroplane(callsign, country, 200, altitude, icao24=icao)


def test_save_can_be_read_by_a_new_storage_instance(tmp_path):
    path = tmp_path / "nested" / "aircraft.json"
    saver = JSONSaver(path)
    saver.add_aeroplane(plane())
    restored = JSONSaver(path).get_aeroplanes()
    assert len(restored) == 1
    assert restored[0].callsign == "DEMO1"
    assert restored[0].altitude == 10000
    assert json.loads(path.read_text(encoding="utf-8"))["aircraft"][0]["icao24"] == "abc001"
    with pytest.raises(TypeError):
        AircraftStorage()


def test_upsert_filter_delete_survive_reopening_without_losing_other_aircraft(tmp_path):
    path = tmp_path / "aircraft.json"
    saver = JSONSaver(path)
    saver.add_aeroplane(plane())
    saver.add_aeroplane(plane("SECOND", "abc002", 300, "United States"))
    saver.add_aeroplane(plane(altitude=11000))
    saver.add_aeroplane(plane(altitude=11000))
    restored = JSONSaver(path)
    assert len(restored.get_aeroplanes()) == 2
    matches = restored.get_aeroplanes(origin_countries=["united states"])
    assert [p.callsign for p in matches] == ["SECOND"]
    assert [p.altitude for p in restored.get_aeroplanes(min_altitude=10000)] == [11000]
    assert len(restored.get_aeroplanes(max_altitude=300)) == 1
    assert restored.delete_aeroplane(plane()) is True
    assert restored.delete_aeroplane(plane()) is False
    assert [p.icao24 for p in JSONSaver(path).get_aeroplanes()] == ["abc002"]
    assert len(json.loads(path.read_text(encoding="utf-8"))["aircraft"]) == 1


def test_identity_without_icao_uses_callsign_and_country_not_unknown_collision(tmp_path):
    saver = JSONSaver(tmp_path / "aircraft.json")
    saver.add_aeroplane(plane(icao=None))
    saver.add_aeroplane(plane(icao=None, altitude=7))
    assert len(saver.get_aeroplanes()) == 1
    with pytest.raises(ValueError, match="identity"):
        saver.add_aeroplane(Aeroplane(None, "Canada", None, None))


@pytest.mark.parametrize("content", ["null", "{}", "false", "4", "[", '[{"callsign": "x"}]'])
def test_invalid_saved_data_is_never_replaced_on_add_or_delete(tmp_path, content):
    path = tmp_path / "aircraft.json"
    path.write_text(content, encoding="utf-8")
    saver = JSONSaver(path)
    for action in (saver.get_aeroplanes, lambda: saver.add_aeroplane(plane()),
                   lambda: saver.delete_aeroplane(plane())):
        with pytest.raises(StorageError):
            action()
        assert path.read_text(encoding="utf-8") == content


def test_failed_atomic_replace_preserves_exact_preimage(tmp_path, monkeypatch):
    path = tmp_path / "aircraft.json"
    saver = JSONSaver(path)
    saver.add_aeroplane(plane())
    before = path.read_bytes()

    def refuse(*args):
        raise PermissionError("isolated simulated denied replace")

    monkeypatch.setattr(os, "replace", refuse)
    with pytest.raises(StorageError):
        saver.add_aeroplane(plane("SECOND", "abc002"))
    assert path.read_bytes() == before
    assert list(tmp_path.iterdir()) == [path]


def test_save_result_replaces_old_country_and_keeps_metadata_on_edit(tmp_path):
    path = tmp_path / "aircraft.json"
    saver = JSONSaver(path)
    saver.save_result("Canada", (42, 83, -140, -52), [plane()])
    second = plane("TWO", "abc002", country="Spain")
    saver.save_result("Испания", (27, 44, -19, 5), [second])
    assert [p.callsign for p in saver.get_aeroplanes()] == ["TWO"]
    saver.add_aeroplane(plane())
    saver.delete_aeroplane(second)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["country"] == "Испания" and data["boundingbox"] == [27, 44, -19, 5]
    assert [p["callsign"] for p in data["aircraft"]] == ["DEMO1"]
