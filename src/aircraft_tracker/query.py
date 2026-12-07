"""Pure filtering and ranking, independent of IO."""
import math
import re

from .models import Aeroplane


def select_aircraft(planes: list[Aeroplane], *, countries: list[str] | None = None,
                    minimum: float | None = None, maximum: float | None = None,
                    top_n: int = 10) -> list[Aeroplane]:
    if type(top_n) is not int or top_n <= 0:
        raise ValueError("top_n must be a positive integer")
    filtered = filter_aircraft(planes, countries=countries, minimum=minimum, maximum=maximum)
    selected = [p for p in filtered if p.altitude is not None]
    return sorted(selected, key=lambda p: p.altitude, reverse=True)[:top_n]


def filter_aircraft(planes: list[Aeroplane], *, countries: list[str] | None = None,
                    minimum: float | None = None, maximum: float | None = None) -> list[Aeroplane]:
    if countries is not None and (
        not isinstance(countries, list)
        or any(not isinstance(c, str) or not c.strip() for c in countries)
    ):
        raise ValueError("countries must be a list of nonempty full country names")
    for value in (minimum, maximum):
        if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))
                                  or not math.isfinite(value)):
            raise ValueError("Altitude bounds must be finite numbers")
    if minimum is not None and maximum is not None and minimum > maximum:
        raise ValueError("Altitude minimum must not exceed maximum")
    names = {country.strip().casefold() for country in countries or []}
    return [p for p in planes if (not names or p.origin_country.casefold() in names)
            and (minimum is None or (p.altitude is not None and p.altitude >= minimum))
            and (maximum is None or (p.altitude is not None and p.altitude <= maximum))]


def parse_altitude_range(text: str) -> tuple[float | None, float | None]:
    if not text.strip():
        return None, None
    number = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)"
    match = re.fullmatch(rf"\s*({number})\s*-\s*({number})\s*", text)
    if match is None:
        raise ValueError("Диапазон в метрах: например -50 - 15000; пусто — все высоты")
    low, high = map(float, match.groups())
    if not math.isfinite(low) or not math.isfinite(high) or low > high:
        raise ValueError("Нужен конечный диапазон: минимум <= максимум")
    return low, high
