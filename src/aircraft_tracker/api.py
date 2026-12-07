"""Explicit country geocoding and anonymous OpenSky states."""
import math
import time
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from pathlib import Path
from threading import Lock
from urllib.parse import urlsplit

import requests

from .errors import APIError, ConfigurationError, StorageError
from .jsonio import read_json, write_json
from .models import Aeroplane

_last_geocode: float | None = None
_geocode_lock = Lock()

USER_AGENT = "SkyproAircraftTracker/1.0 (educational desktop CLI)"


def _get_json(session: requests.Session, endpoint: str, params: dict):
    session.trust_env = False  # Never inherit netrc BasicAuth or a proxy workaround.
    try:
        response = session.get(endpoint, params=params, headers={"User-Agent": USER_AGENT},
                               timeout=(5, 20), allow_redirects=False)
    except requests.RequestException as exc:
        raise APIError(f"Network request failed ({type(exc).__name__}); no retry was made") from exc
    try:
        if response.status_code != 200:
            hint = ("Access denied; stop, do not bypass"
                    if response.status_code in (401, 403) else "")
            if response.status_code == 429:
                hint = "Rate limit reached; stop and respect the provider's retry interval"
            raise APIError(f"HTTP {response.status_code}. {hint} No automatic retry or redirect.")
        try:
            return response.json()
        except ValueError as exc:
            raise APIError("Service response is not valid JSON") from exc
    finally:
        response.close()


def _endpoint(value: str | None, *, geocoding: bool = False) -> str:
    if not isinstance(value, str) or not value:
        raise ConfigurationError(
            "Choose your own/authorized Nominatim endpoint; public service is disabled")
    if "\\" in value or any(ord(char) <= 32 or ord(char) == 127 for char in value):
        raise ConfigurationError("Endpoint contains ambiguous whitespace or backslashes")
    try:
        parsed = urlsplit(value)
        host = (parsed.hostname or "").rstrip(".").lower()
    except ValueError as exc:
        raise ConfigurationError("Endpoint is not a valid URL") from exc
    if "%" in parsed.netloc or not host.isascii():
        raise ConfigurationError(
            "Endpoint host must be literal ASCII (use an explicit punycode host)")
    if host == "nominatim.openstreetmap.org" or host.endswith(".nominatim.openstreetmap.org"):
        raise ConfigurationError(
            "Public Nominatim is not permitted for vehicle tracking. Use your own/authorized "
            "endpoint: https://operations.osmfoundation.org/policies/nominatim/")
    if (not host or parsed.username or parsed.password or parsed.query or parsed.fragment
            or not (parsed.scheme == "https" or
                    (parsed.scheme == "http" and host in {"127.0.0.1", "localhost", "::1"}))):
        raise ConfigurationError(
            "Endpoint must be HTTPS (HTTP only on loopback), without credentials/query/fragment")
    return value


def _country(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Country must be nonempty text")
    return value.strip()


@dataclass(frozen=True)
class BoundingBox:
    south: float
    north: float
    west: float
    east: float

    def __post_init__(self) -> None:
        coordinates = (self.south, self.north, self.west, self.east)
        if any(isinstance(v, bool) or not isinstance(v, (int, float))
               or not math.isfinite(v) for v in coordinates):
            raise ValueError("Bounding box requires finite coordinates")
        if not (-90 <= self.south < self.north <= 90
                and -180 <= self.west < self.east <= 180):
            raise ValueError("Bounding box is outside WGS84 or reversed/degenerate")

    @classmethod
    def from_nominatim(cls, result) -> "BoundingBox":
        try:
            if (not isinstance(result, list) or not result or not isinstance(result[0], dict)
                    or result[0].get("addresstype") != "country"):
                raise ValueError("Country not found or response is not a country")
            return cls(*map(float, result[0]["boundingbox"]))
        except (ValueError, KeyError, TypeError) as exc:
            raise APIError(f"Invalid Nominatim country bounding box: {exc}") from exc


class CountryLocator(ABC):
    @abstractmethod
    def get_bbox(self, country: str) -> BoundingBox:
        """Resolve one explicitly requested country."""


class StateSource(ABC):
    @abstractmethod
    def get_states(self, bbox: BoundingBox) -> dict:
        """Return the latest state-vector payload for this box."""


class API(ABC):
    @abstractmethod
    def get_coordinates(self, country: str) -> BoundingBox:
        """Get a country's bounding rectangle."""

    @abstractmethod
    def get_aeroplanes(self, country: str) -> dict:
        """Get state vectors over that rectangle."""


class NominatimClient(CountryLocator):
    def __init__(self, endpoint: str | None = None, *, cache_path: Path | None = None,
                 session=None) -> None:
        self.endpoint = _endpoint(endpoint, geocoding=True)
        self.session = session or requests.Session()
        self.cache_path = Path(cache_path) if cache_path is not None else Path("data/geocodes.json")

    def get_bbox(self, country: str) -> BoundingBox:
        global _last_geocode
        country = _country(country)
        key = self.endpoint + "|" + country.casefold()
        # One process, serial requests; no bulk lookup, autocomplete or background loop.
        with _geocode_lock:
            cache = read_json(self.cache_path, missing={})
            try:
                if not isinstance(cache, dict):
                    raise ValueError("root must be an object")
                for item in cache.values():
                    BoundingBox(**item)
            except (TypeError, ValueError) as exc:
                raise StorageError(f"Invalid geocode cache {self.cache_path}: {exc}") from exc
            if key in cache:
                return BoundingBox(**cache[key])
            now = time.monotonic()
            if _last_geocode is not None and now - _last_geocode < 1:
                time.sleep(1 - (now - _last_geocode))
            _last_geocode = time.monotonic()
            result = _get_json(self.session, self.endpoint, {
                "country": country, "format": "jsonv2", "limit": 1, "featureType": "country"
            })
            bbox = BoundingBox.from_nominatim(result)
            cache[key] = asdict(bbox)
            write_json(self.cache_path, cache)
            return bbox


class OpenSkyClient(StateSource):
    def __init__(self, endpoint: str = "https://opensky-network.org/api/states/all", *,
                 session=None) -> None:
        self.endpoint = _endpoint(endpoint)
        self.session = session or requests.Session()

    def get_states(self, bbox: BoundingBox) -> dict:
        payload = _get_json(self.session, self.endpoint, {
            "lamin": bbox.south, "lamax": bbox.north, "lomin": bbox.west, "lomax": bbox.east
        })
        try:
            Aeroplane.cast_to_object_list(payload)
            if type(payload.get("time")) is not int or payload["time"] < 0:
                raise ValueError("time must be a nonnegative integer Unix timestamp")
        except ValueError as exc:
            raise APIError(f"Invalid OpenSky response: {exc}") from exc
        return payload


class AeroplanesAPI(API):
    def __init__(self, geocoder: CountryLocator, states: StateSource | None = None) -> None:
        self.geocoder = geocoder
        self.states = states or OpenSkyClient()

    def get_coordinates(self, country: str) -> BoundingBox:
        return self.geocoder.get_bbox(country)

    def get_aeroplanes(self, country: str) -> dict:
        return self.states.get_states(self.get_coordinates(country))
