import json

from test_api import GEO, STATE, Transport

from aircraft_tracker.api import AeroplanesAPI, NominatimClient, OpenSkyClient
from aircraft_tracker.cli import main, user_interaction
from aircraft_tracker.sources import SnapshotAPI
from aircraft_tracker.storage import JSONSaver


def test_console_asks_country_top_country_filter_range_and_reads_saved_json(tmp_path):
    high = STATE.copy()
    high[0:3] = ["abc002", "HIGH", "United States"]
    high[7] = 10000
    unknown = STATE.copy()
    unknown[0:3] = ["abc003", "UNKNOWN", "United States"]
    unknown[7] = None
    low = STATE.copy()
    low[0:3] = ["abc004", "LOW", "United States"]
    low[7] = 0
    transport = Transport(GEO, {"time": 100, "states": [STATE, high, unknown, low]})
    api = AeroplanesAPI(
        NominatimClient("https://geo.example.test/search",
                        session=transport, cache_path=tmp_path / "cache.json"),
        OpenSkyClient(session=transport))
    answers = iter(["Canada", "2", "United States", "-50 - 15000"])
    prompts, messages = [], []

    def reply(prompt):
        prompts.append(prompt)
        return next(answers)

    path = tmp_path / "aircraft.json"
    result = user_interaction(api, JSONSaver(path), input_fn=reply, output=messages.append)
    assert len(prompts) == 4
    assert result == 0
    assert len(JSONSaver(path).get_aeroplanes()) == 4
    text = "\n".join(messages)
    assert "HIGH" in text and "LOW" in text
    assert "SYNTH1" not in text and "UNKNOWN |" not in text
    assert text.index("HIGH") < text.index("LOW")
    assert "неизвестной высотой: 1" in text
    assert "м/с" in text and "барометрическая" in text
    assert "100" in text  # Exact source timestamp, not an invented observation time.


def test_cli_invalid_interactive_values_reprompt_before_fetch(tmp_path):
    path = tmp_path / "snapshot.json"
    path.write_text(json.dumps({"time": 100, "states": [STATE]}), encoding="utf-8")
    answers = iter(["", "Canada", "bad", "0", "1", "Canada", "20 - 1", "0 - 10000"])
    messages = []
    result = user_interaction(SnapshotAPI(path), JSONSaver(tmp_path / "saved.json"),
                              input_fn=lambda _: next(answers), output=messages.append)
    assert result == 0
    assert sum("Ошибка ввода" in text for text in messages) == 4
    assert "SYNTH1" in "\n".join(messages)


def test_main_offline_entrypoint_and_explicit_delete(tmp_path, capsys):
    source = tmp_path / "snapshot.json"
    source.write_text(json.dumps({"time": 100, "states": [STATE]}), encoding="utf-8")
    path = tmp_path / "saved.json"
    args = ["--offline", str(source), "--store", str(path), "--country", "Canada",
            "--top", "2", "--registrations", "Canada", "--altitude-range", "0 - 15000"]
    assert main(args) == 0
    assert len(JSONSaver(path).get_aeroplanes()) == 1
    assert "ОФЛАЙН" in capsys.readouterr().out
    before = path.read_bytes()
    assert main(["--store", str(path), "--delete-icao", "abc001"]) == 2
    assert path.read_bytes() == before
    assert main(["--store", str(path), "--delete-icao", "abc001", "--confirm-delete"]) == 0
    assert JSONSaver(path).get_aeroplanes() == []
    assert "Удалено: 1" in capsys.readouterr().out


def test_no_source_does_not_silently_enable_public_geocoding(tmp_path, capsys):
    assert main(["--store", str(tmp_path / "saved.json")]) == 2
    text = capsys.readouterr().err
    assert "--offline" in text and "--live" in text
    assert not (tmp_path / "saved.json").exists()


def test_public_endpoint_is_denied_even_with_live_opt_in(tmp_path, capsys):
    assert main(["--live", "--nominatim-url", "https://nominatim.openstreetmap.org/search",
                 "--store", str(tmp_path / "saved.json")]) == 2
    assert "Public Nominatim" in capsys.readouterr().err


def test_file_errors_and_invalid_flags_do_not_print_traceback(tmp_path, capsys):
    assert main(["--offline", str(tmp_path / "missing.json"), "--country", "Canada", "--top", "1",
                 "--registrations", "", "--altitude-range", "",
                 "--store", str(tmp_path / "saved.json")]) == 2
    assert "Ошибка" in capsys.readouterr().err
    assert not (tmp_path / "saved.json").exists()
