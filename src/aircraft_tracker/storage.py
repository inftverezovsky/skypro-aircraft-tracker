"""Replaceable storage interface and JSON implementation."""
from abc import ABC, abstractmethod
from pathlib import Path

from .errors import StorageError
from .jsonio import read_json, write_json
from .models import Aeroplane
from .query import filter_aircraft

_FIELDS = ("callsign", "origin_country", "velocity", "altitude", "icao24",
           "on_ground", "geo_altitude")


def _identity(plane: Aeroplane) -> tuple:
    if not isinstance(plane, Aeroplane):
        raise ValueError("An Aeroplane is required")
    if plane.icao24:
        return ("icao24", plane.icao24)
    if plane.callsign:
        return ("callsign", plane.callsign, plane.origin_country.casefold())
    raise ValueError("Cannot save aircraft without an identity (icao24 or callsign)")


class AircraftStorage(ABC):
    @abstractmethod
    def add_aeroplane(self, aeroplane: Aeroplane) -> None:
        """Save one aircraft without discarding unrelated records."""

    @abstractmethod
    def save_result(self, country: str, bounds: tuple, planes: list[Aeroplane]) -> None:
        """Заменить прошлую выборку результатом нового запроса."""

    @abstractmethod
    def get_aeroplanes(self, **criteria) -> list[Aeroplane]:
        """Read records matching supplied criteria."""

    @abstractmethod
    def delete_aeroplane(self, aeroplane: Aeroplane) -> bool:
        """Delete one matching identity; report whether it existed."""


class JSONSaver(AircraftStorage):
    def __init__(self, filename: str | Path = "data/aircraft.json") -> None:
        self.path = Path(filename)

    def _read(self) -> tuple[dict, list[Aeroplane]]:
        data = read_json(self.path, missing={"aircraft": []})
        try:
            if not isinstance(data, dict) or not isinstance(data.get("aircraft"), list):
                raise ValueError("Нет списка самолётов")
            records = [Aeroplane(**record) for record in data.pop("aircraft")]
            identities = [_identity(record) for record in records]
            if len(set(identities)) != len(identities):
                raise ValueError("duplicate aircraft identities; resolve explicitly before writing")
            return data, records
        except (ValueError, TypeError) as exc:
            raise StorageError(f"Invalid aircraft file {self.path}: {exc}") from exc

    def _write(self, info: dict, records: list[Aeroplane]) -> None:
        info["aircraft"] = [{field: getattr(p, field) for field in _FIELDS} for p in records]
        write_json(self.path, info)

    def save_result(self, country: str, bounds: tuple, planes: list[Aeroplane]) -> None:
        unique = {_identity(p): p for p in planes}
        self._write({"country": country, "boundingbox": bounds}, list(unique.values()))

    def add_aeroplane(self, aeroplane: Aeroplane) -> None:
        info, planes = self._read()
        records = {_identity(p): p for p in planes}
        records[_identity(aeroplane)] = aeroplane
        self._write(info, list(records.values()))

    def get_aeroplanes(self, *, origin_countries: list[str] | None = None,
                       min_altitude: float | None = None,
                       max_altitude: float | None = None) -> list[Aeroplane]:
        return filter_aircraft(self._read()[1], countries=origin_countries,
                               minimum=min_altitude, maximum=max_altitude)

    def delete_aeroplane(self, aeroplane: Aeroplane) -> bool:
        key = _identity(aeroplane)
        info, records = self._read()
        kept = [p for p in records if _identity(p) != key]
        if len(kept) == len(records):
            return False
        self._write(info, kept)
        return True
