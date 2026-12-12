import json
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
import requests

from aircraft_tracker.cli import main

COUNTRY = [{"addresstype": "country", "name": "Испания",
            "boundingbox": ["27", "44", "-19", "5"]}]
STATES = {"states": [
    ["abc001", "LOW  ", "Spain", 1, 1, 0, 40, 100, False, 50, 0, 0, None, 105],
    ["abc002", "HIGH", "United States", 1, 1, 0, 40, 9000, False, 250, 0, 0, None, 9100],
    ["abc003", None, "Spain", 1, 1, 0, 40, None, True, 0, 0, 0, None, None],
]}
FILE = Path("data/aircraft.json")


def response(data):
    reply = Mock(status_code=200)
    reply.json.return_value = data
    return reply


@patch("requests.get")
def test_country_then_both_requests_then_json_before_menu(get, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.argv", ["aircraft-tracker"])
    get.side_effect = [response(COUNTRY), response(STATES)]
    prompts = []

    def answer(prompt):
        prompts.append(prompt)
        if len(prompts) == 1:
            assert "стран" in prompt and not get.called
            return " Испания "
        assert get.call_count == 2
        text = FILE.read_text(encoding="utf-8")
        assert "Испания" in text and "\n  " in text
        data = json.loads(text)
        assert data["country"] == "Испания"
        assert data["boundingbox"] == [27, 44, -19, 5]
        assert len(data["aircraft"]) == 3
        assert data["aircraft"][1]["altitude"] == 9000
        return "0"

    monkeypatch.setattr("builtins.input", answer)
    assert main() == 0
    assert len(prompts) == 2
    geo, sky = get.call_args_list
    assert geo.args[0] == "https://nominatim.openstreetmap.org/search"
    assert geo.kwargs["params"]["country"] == "Испания"
    assert sky.args[0] == "https://opensky-network.org/api/states/all"
    assert sky.kwargs["params"] == {"lamin": 27, "lamax": 44, "lomin": -19, "lomax": 5}


@pytest.mark.parametrize("answers,expected,absent", [
    (["1", "1"], "HIGH | United States", "LOW | Spain"),
    (["2", "", "2", "spain"], "LOW | Spain", "HIGH | United States"),
    (["2", "United States"], "HIGH | United States", "LOW | Spain"),
    (["3", "100 - 200"], "LOW | Spain", "HIGH | United States"),
    (["3", "101-150"], "Ничего не найдено", "LOW | Spain"),
    (["9", "1", "0", "1", "abc", "1", "2"], "HIGH | United States", "Traceback"),
    (["3", "200-100", "3", "100-100"], "LOW | Spain", "HIGH | United States"),
])
@patch("requests.get")
def test_menu(get, answers, expected, absent, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    get.side_effect = [response(COUNTRY), response(STATES)]
    with patch("builtins.input", side_effect=[" ", "Spain", *answers, "0"]):
        assert main() == 0
    output = capsys.readouterr().out
    assert expected in output and absent not in output
    assert get.call_count == 2
    assert get.call_args_list[0].kwargs["params"]["country"] == "Spain"
    assert len(json.loads(FILE.read_text(encoding="utf-8"))["aircraft"]) == 3


@patch("requests.get")
def test_empty_response_replaces_previous_selection(get, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    get.side_effect = [response(COUNTRY), response(STATES), response(COUNTRY),
                       response({"states": None})]
    with patch("builtins.input", side_effect=["Spain", "0", "Испания"]):
        assert main() == 0
        assert main() == 0
    assert json.loads(FILE.read_text(encoding="utf-8"))["aircraft"] == []


@pytest.mark.parametrize("failure", [[], requests.Timeout(), [{"boundingbox": [1, 2]}]])
@patch("requests.get")
def test_country_error_preserves_previous_result(get, failure, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    FILE.parent.mkdir()
    FILE.write_text("{}", encoding="utf-8")
    get.side_effect = [failure if isinstance(failure, Exception) else response(failure)]
    with patch("builtins.input", side_effect=["Spain"]):
        assert main() == 1
    assert "Ошибка" in capsys.readouterr().out
    assert get.call_count == 1
    assert FILE.read_text(encoding="utf-8") == "{}"


@patch("requests.get")
def test_duplicated_state_has_same_count_in_file_and_console(get, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    get.side_effect = [response(COUNTRY), response({"states": [STATES["states"][0]] * 2})]
    with patch("builtins.input", side_effect=["Spain", "1", "3", "0"]):
        assert main() == 0
    assert len(json.loads(FILE.read_text(encoding="utf-8"))["aircraft"]) == 1
    output = capsys.readouterr().out
    assert "Самолётов: 1." in output
    assert output.count("LOW | Spain") == 1


@patch("requests.get")
def test_no_menu_on_write_error(get, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    FILE.parent.touch()
    get.side_effect = [response(COUNTRY), response(STATES)]
    with patch("builtins.input", side_effect=["Spain"]):
        assert main() == 1
    assert "Не удалось записать" in capsys.readouterr().out


def test_cancel_before_request(capsys):
    with patch("builtins.input", side_effect=KeyboardInterrupt):
        assert main() == 0
    assert "завершена" in capsys.readouterr().out
