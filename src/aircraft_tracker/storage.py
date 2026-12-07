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
    def add_aeroplanes(self, aeroplanes: list[Aeroplane]) -> None:
        """Save a complete batch; connectors own their transaction semantics."""

    @abstractmethod
    def get_aeroplanes(self, **criteria) -> list[Aeroplane]:
        """Read records matching supplied criteria."""

    @abstractmethod
    def delete_aeroplane(self, aeroplane: Aeroplane) -> bool:
        """Delete one matching identity; report whether it existed."""


class JSONSaver(AircraftStorage):
    def __init__(self, filename: str | Path = "data/aircraft.json") -> None:
        self.path = Path(filename)

    def _read(self) -> list[Aeroplane]:
        data = read_json(self.path, missing=[])
        try:
            if not isinstance(data, list):
                raise ValueError("root must be a list")
            records = [Aeroplane(**record) for record in data]
            identities = [_identity(record) for record in records]
            if len(set(identities)) != len(identities):
                raise ValueError("duplicate aircraft identities; resolve explicitly before writing")
            return records
        except (ValueError, TypeError) as exc:
            raise StorageError(f"Invalid aircraft file {self.path}: {exc}") from exc

    def _write(self, records: list[Aeroplane]) -> None:
        write_json(self.path, [
            {field: getattr(item, field) for field in _FIELDS} for item in records
        ])

    def add_aeroplane(self, aeroplane: Aeroplane) -> None:
        self.add_aeroplanes([aeroplane])

    def add_aeroplanes(self, aeroplanes: list[Aeroplane]) -> None:
        incoming = {_identity(p): p for p in aeroplanes}
        records = {_identity(p): p for p in self._read()}
        if not incoming:
            return
        records.update(incoming)
        self._write(list(records.values()))

    def get_aeroplanes(self, *, origin_countries: list[str] | None = None,
                       min_altitude: float | None = None,
                       max_altitude: float | None = None) -> list[Aeroplane]:
        return filter_aircraft(self._read(), countries=origin_countries,
                               minimum=min_altitude, maximum=max_altitude)

    def delete_aeroplane(self, aeroplane: Aeroplane) -> bool:
        key = _identity(aeroplane)
        records = self._read()
        kept = [p for p in records if _identity(p) != key]
        if len(kept) == len(records):
            return False
        self._write(kept)
        return True
