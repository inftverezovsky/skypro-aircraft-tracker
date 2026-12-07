import json
from urllib.parse import parse_qs, urlsplit

import pytest
import requests

from aircraft_tracker.api import API, AeroplanesAPI, BoundingBox, NominatimClient, OpenSkyClient
from aircraft_tracker.errors import APIError, ConfigurationError
from aircraft_tracker.models import Aeroplane
from aircraft_tracker.storage import JSONSaver

GEO = [{"name": "Canada", "addresstype": "country",
        "boundingbox": ["41.6765597", "83.3362128", "-141.0027500", "-52.3237664"]}]
STATE = ["abc001", "SYNTH1 ", "Canada", 100, 100, -90, 50, 9000, False,
         200, 180, 0, None, 9200, None, False, 0]


class Transport(requests.Session):
    """Only send is substituted; Requests still builds every real request."""
    def __init__(self, *responses):
        super().__init__()
        self.responses = list(responses)
        self.sent = []

    def send(self, request, **kwargs):
        self.sent.append((request, kwargs))
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        status, body = item if isinstance(item, tuple) else (200, item)
        response = requests.Response()
        response.status_code = status
        response._content = (body if isinstance(body, str) else json.dumps(body)).encode()
        response._content_consumed = True
        response.url = request.url
        response.request = request
        response.headers["Content-Type"] = "application/json"
        return response


def test_real_clients_country_to_bbox_to_states_to_durable_json(tmp_path):
    transport = Transport(GEO, {"time": 100, "states": [STATE]})
    api = AeroplanesAPI(NominatimClient("https://geo.example.test/search",
                        cache_path=tmp_path / "cache.json", session=transport),
                        OpenSkyClient(session=transport))
    planes = Aeroplane.cast_to_object_list(api.get_aeroplanes("Canada"))
    assert len(planes) == 1
    assert planes[0].altitude == 9000 and planes[0].velocity == 200
    saver = JSONSaver(tmp_path / "aircraft.json")
    saver.add_aeroplane(planes[0])
    assert JSONSaver(saver.path).get_aeroplanes()[0].callsign == "SYNTH1"
    assert len(transport.sent) == 2
    geo, sky = [parse_qs(urlsplit(req.url).query) for req, _ in transport.sent]
    assert geo == {"country": ["Canada"], "format": ["jsonv2"], "limit": ["1"],
                   "featureType": ["country"]}
    assert sky == {"lamin": ["41.6765597"], "lamax": ["83.3362128"],
                   "lomin": ["-141.00275"], "lomax": ["-52.3237664"]}
    for request, options in transport.sent:
        assert request.headers["User-Agent"].startswith("SkyproAircraftTracker/")
        assert "Authorization" not in request.headers
        assert options["timeout"] == (5, 20)
        assert options["allow_redirects"] is False
    with pytest.raises(TypeError):
        API()


@pytest.mark.parametrize("endpoint", [
    None, "https://nominatim.openstreetmap.org/search",
    "http://nominatim.openstreetmap.org/search", "https://NOMINATIM.OPENSTREETMAP.ORG./search",
    "https://sub.nominatim.openstreetmap.org/search", "ftp://geo.example.test/search",
    "https://user:password@geo.example.test/search", "https://geo.example.test/search?q=x"])
def test_public_geocoder_or_unsafe_endpoint_fails_before_network(endpoint):
    transport = Transport(GEO)
    with pytest.raises(ConfigurationError):
        NominatimClient(endpoint, session=transport)
    assert transport.sent == []


@pytest.mark.parametrize("response", [
    (403, {}), (429, {}), (503, {}), (302, {}),
    "not json", requests.Timeout("isolated timeout"), requests.ConnectionError("isolated DNS")])
def test_http_errors_are_clear_and_are_never_retried(response):
    transport = Transport(response)
    with pytest.raises(APIError):
        OpenSkyClient(session=transport).get_states(BoundingBox(1, 2, 3, 4))
    assert len(transport.sent) == 1
    assert transport.trust_env is False


@pytest.mark.parametrize("response", [
    [], {}, [{"boundingbox": ["1", "2"]}],
    [{"boundingbox": ["91", "92", "0", "1"]}],
    [{"boundingbox": ["2", "1", "0", "1"]}],
    [{"boundingbox": ["1", "2", "nan", "1"]}],
    [{"addresstype": "city", "boundingbox": ["1", "2", "3", "4"]}]])
def test_invalid_or_noncountry_geocode_is_not_forwarded(tmp_path, response):
    transport = Transport(response)
    api = AeroplanesAPI(
        NominatimClient("https://geo.example.test/search",
                        cache_path=tmp_path / "cache.json", session=transport),
        OpenSkyClient(session=transport))
    with pytest.raises(APIError):
        api.get_aeroplanes("Canada")
    assert len(transport.sent) == 1


@pytest.mark.parametrize("country", ["", "   ", None, 1])
def test_invalid_country_is_rejected_without_transport(tmp_path, country):
    transport = Transport(GEO)
    geocoder = NominatimClient("https://geo.example.test/search", session=transport,
                               cache_path=tmp_path / "cache.json")
    with pytest.raises(ValueError):
        geocoder.get_bbox(country)
    assert transport.sent == []
