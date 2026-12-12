"""Получение границ страны и сводки OpenSky."""
import os
from abc import ABC, abstractmethod
from functools import lru_cache

import requests

from .errors import APIError
from .models import Aeroplane

NOMINATIM = os.getenv("NOMINATIM_URL", "https://nominatim.openstreetmap.org/search")
OPENSKY = "https://opensky-network.org/api/states/all"
HEADERS = {
    "User-Agent": "Skypro3508/1.1 (+https://github.com/inftverezovsky/skypro-aircraft-tracker)"
}
Bounds = tuple[float, float, float, float]


def _get_json(service: str, url: str, params: dict):
    try:
        response = requests.get(url, params=params, headers=HEADERS, timeout=20)
        if response.status_code == 429:
            raise APIError(f"{service}: превышен лимит запросов. Попробуйте позже.")
        if response.status_code != 200:
            raise APIError(f"{service} вернул ошибку HTTP {response.status_code}.")
        return response.json()
    except ValueError as exc:
        raise APIError(f"{service} вернул некорректный JSON.") from exc
    except requests.RequestException as exc:
        raise APIError(f"Нет ответа от {service}. Проверьте подключение к интернету.") from exc


class API(ABC):
    @abstractmethod
    def get_coordinates(self, country: str) -> Bounds:
        """Крайние широты и долготы страны: юг, север, запад, восток."""

    @abstractmethod
    def get_aeroplanes(self, bounds: Bounds) -> list[Aeroplane]:
        """Самолёты в указанной области."""


class AeroplanesAPI(API):
    @lru_cache(maxsize=32)
    def get_coordinates(self, country: str) -> Bounds:
        places = _get_json("Nominatim", NOMINATIM, {
            "country": country, "format": "jsonv2", "featureType": "country", "limit": 1,
        })
        if places == []:
            raise APIError("Страна не найдена. Проверьте название.")
        try:
            place = places[0]
            box = place["boundingbox"]
            if place.get("addresstype") != "country" or not isinstance(box, list):
                raise ValueError
            if any(isinstance(value, bool) for value in box):
                raise ValueError
            south, north, west, east = map(float, box)
            if not (-90 <= south < north <= 90 and -180 <= west < east <= 180):
                raise ValueError
            return south, north, west, east
        except (KeyError, IndexError, TypeError, ValueError, OverflowError) as exc:
            raise APIError("Nominatim не вернул корректные границы страны.") from exc

    def get_aeroplanes(self, bounds: Bounds) -> list[Aeroplane]:
        south, north, west, east = bounds
        data = _get_json("OpenSky", OPENSKY, {
            "lamin": south, "lamax": north, "lomin": west, "lomax": east,
        })
        try:
            return Aeroplane.cast_to_object_list(data)
        except (ValueError, OverflowError) as exc:
            raise APIError("OpenSky вернул некорректные данные о самолётах.") from exc
