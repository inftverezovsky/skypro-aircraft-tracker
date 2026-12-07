"""Validated aircraft state values."""

import math
import re


def _number(value: float | None, name: str, *, nonnegative: bool = False) -> float | None:
    if value is None:
        return None
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value) or (nonnegative and value < 0)):
        raise ValueError(f"{name}: expected a finite number" + (" >= 0" if nonnegative else ""))
    return float(value)


class Aeroplane:
    """Aircraft values in SI units; altitude means barometric altitude."""

    __slots__ = ("__callsign", "__origin_country", "__velocity", "__altitude",
                 "__icao24", "__on_ground", "__geo_altitude")
    __callsign: str | None
    __origin_country: str
    __velocity: float | None
    __altitude: float | None
    __icao24: str | None
    __on_ground: bool
    __geo_altitude: float | None

    def __init__(self, callsign: str | None, origin_country: str,
                 velocity: float | None, altitude: float | None, *,
                 icao24: str | None = None, on_ground: bool = False,
                 geo_altitude: float | None = None) -> None:
        if callsign is not None and not isinstance(callsign, str):
            raise ValueError("callsign: expected text or None")
        if not isinstance(origin_country, str) or not origin_country.strip():
            raise ValueError("origin_country: expected nonempty text")
        if icao24 is not None and (not isinstance(icao24, str)
                                   or re.fullmatch(r"[0-9a-f]{6}", icao24) is None):
            raise ValueError("icao24: expected six lowercase hex characters")
        if type(on_ground) is not bool:
            raise ValueError("on_ground: expected bool")
        self.__callsign = callsign.strip() or None if callsign is not None else None
        self.__origin_country = origin_country.strip()
        self.__velocity = _number(velocity, "velocity", nonnegative=True)
        self.__altitude = _number(altitude, "altitude")
        self.__icao24 = icao24
        self.__on_ground = on_ground
        self.__geo_altitude = _number(geo_altitude, "geo_altitude")

    @property
    def callsign(self) -> str | None:
        return self.__callsign

    @property
    def origin_country(self) -> str:
        return self.__origin_country

    @property
    def velocity(self) -> float | None:
        return self.__velocity

    @property
    def altitude(self) -> float | None:
        return self.__altitude

    @property
    def icao24(self) -> str | None:
        return self.__icao24

    @property
    def on_ground(self) -> bool:
        return self.__on_ground

    @property
    def geo_altitude(self) -> float | None:
        return self.__geo_altitude

    @classmethod
    def cast_to_object_list(cls, payload: dict) -> list["Aeroplane"]:
        """Parse the documented OpenSky state-vector indexes."""
        if not isinstance(payload, dict) or "states" not in payload:
            raise ValueError("OpenSky response must contain states")
        rows = payload["states"]
        if rows is None:
            return []
        if not isinstance(rows, list):
            raise ValueError("OpenSky states must be a list or null")
        result = []
        for index, row in enumerate(rows):
            if not isinstance(row, list) or len(row) < 14:
                raise ValueError(f"Invalid state vector at index {index}")
            try:
                result.append(cls(row[1], row[2], row[9], row[7], icao24=row[0],
                                  on_ground=row[8], geo_altitude=row[13]))
            except ValueError as exc:
                raise ValueError(f"Invalid state at index {index}: {exc}") from exc
        return result

    def _compare(self, other: "Aeroplane", attribute: str) -> int:
        if not isinstance(other, Aeroplane):
            raise TypeError("Only Aeroplane objects can be compared")
        left, right = getattr(self, attribute), getattr(other, attribute)
        if left is None or right is None:
            raise ValueError(f"Cannot compare unknown {attribute}")
        return (left > right) - (left < right)

    def compare_altitude(self, other: "Aeroplane") -> int:
        """Return -1, 0, 1 by barometric altitude; unknown values cannot rank."""
        return self._compare(other, "altitude")

    def compare_speed(self, other: "Aeroplane") -> int:
        """Return -1, 0, 1 by velocity in m/s."""
        return self._compare(other, "velocity")

    def __lt__(self, other: "Aeroplane") -> bool:
        return self.compare_altitude(other) < 0

    def __le__(self, other: "Aeroplane") -> bool:
        return self.compare_altitude(other) <= 0

    def __gt__(self, other: "Aeroplane") -> bool:
        return self.compare_altitude(other) > 0

    def __ge__(self, other: "Aeroplane") -> bool:
        return self.compare_altitude(other) >= 0
