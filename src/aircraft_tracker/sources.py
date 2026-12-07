"""Explicit offline sources, never labelled as current network data."""
from pathlib import Path

from .api import API, BoundingBox, CountryLocator, _country
from .errors import APIError
from .jsonio import read_json
from .models import Aeroplane


class SavedCountryLocator(CountryLocator):
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def get_bbox(self, country: str) -> BoundingBox:
        country = _country(country)
        data = read_json(self.path)
        box = BoundingBox.from_nominatim(data)
        if data[0].get("name", "").casefold() != country.casefold():
            raise ValueError("Saved bounding box country does not match the requested country")
        return box


class SnapshotAPI(API):
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def get_coordinates(self, country: str) -> BoundingBox:
        raise ValueError("A saved OpenSky snapshot has no authoritative country bounding box")

    def get_aeroplanes(self, country: str) -> dict:
        _country(country)
        data = read_json(self.path)
        try:
            Aeroplane.cast_to_object_list(data)
        except ValueError as exc:
            raise APIError(f"Invalid saved OpenSky snapshot: {exc}") from exc
        return data
