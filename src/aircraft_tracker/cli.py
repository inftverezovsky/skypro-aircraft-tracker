"""Console interaction and composition root."""
import argparse
import os
import re
import sys
from pathlib import Path

from .api import API, AeroplanesAPI, NominatimClient, OpenSkyClient, _country
from .errors import ConfigurationError, TrackerError
from .models import Aeroplane
from .query import parse_altitude_range, select_aircraft
from .sources import SavedCountryLocator, SnapshotAPI
from .storage import AircraftStorage, JSONSaver


def user_interaction(api: API, storage: AircraftStorage, *, country: str | None = None,
                     top_n: int | None = None, registrations: str | None = None,
                     altitude_range: str | None = None, input_fn=input, output=print) -> int:
    country = _ask(country, "Введите название страны: ", _country, input_fn, output)
    top_n = _ask(top_n, "Введите количество самолетов для топ N: ", _positive, input_fn, output)
    registrations = _ask(registrations, "Страны регистрации через ; (пусто — все): ",
                         lambda text: text, input_fn, output)
    bounds = _ask(altitude_range, "Диапазон высот, м (например -50 - 15000; пусто — все): ",
                  parse_altitude_range, input_fn, output)
    countries = [part.strip() for part in registrations.split(";") if part.strip()]
    storage.get_aeroplanes()  # Fail on damaged saved data before any network request.
    payload = api.get_aeroplanes(country)
    planes = Aeroplane.cast_to_object_list(payload)
    storage.add_aeroplanes(planes)
    current = {_key(plane) for plane in planes}
    # Reopen saved data, but do not mix earlier countries' observations into this result.
    saved = [p for p in storage.get_aeroplanes(origin_countries=countries) if _key(p) in current]
    unknown = sum(p.altitude is None for p in saved)
    selected = select_aircraft(saved, minimum=bounds[0], maximum=bounds[1], top_n=top_n)
    output(f"Получено: {len(planes)}. Сохранено/обновлено: {len(current)}. "
           f"Время источника (Unix): {payload.get('time', 'неизвестно')}.")
    output(f"Исключено из топа с неизвестной высотой: {unknown}.")
    output("Позывной | ICAO24 | Страна регистрации | Скорость, м/с | Высота барометрическая, м")
    for plane in selected:
        velocity = "неизвестно" if plane.velocity is None else f"{plane.velocity:g}"
        output(f"{plane.callsign or 'неизвестно'} | {plane.icao24 or '—'} | "
               f"{plane.origin_country} | {velocity} | {plane.altitude:g}")
    if not selected:
        output("По заданным критериям самолеты с известной высотой не найдены.")
    return 0


def _ask(value, prompt, parser, input_fn, output):
    if value is not None:
        return parser(value)
    while True:
        try:
            return parser(input_fn(prompt))
        except ValueError as exc:
            output(f"Ошибка ввода: {exc}")


def _positive(value) -> int:
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ValueError("N должно быть целым положительным числом")
    parsed = int(value)
    if parsed <= 0:
        raise ValueError("N должно быть целым положительным числом")
    return parsed


def _key(plane: Aeroplane) -> tuple:
    return (plane.icao24,) if plane.icao24 else (plane.callsign, plane.origin_country.casefold())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Трекер самолетов: явный источник, JSON, топ по высоте")
    parser.add_argument("--live", action="store_true",
                        help="Один анонимный запрос OpenSky; без повторов")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--offline", type=Path,
                        help="Сохраненный OpenSky JSON; без сетевых запросов")
    source.add_argument("--bbox-file", type=Path,
                        help="Nominatim JSON страны; геокодирование без сети")
    source.add_argument("--nominatim-url", help="Свой/разрешенный Nominatim /search endpoint")
    parser.add_argument("--opensky-url", default=os.environ.get(
        "OPENSKY_URL", "https://opensky-network.org/api/states/all"))
    parser.add_argument("--cache", type=Path, default=Path("data/geocodes.json"))
    parser.add_argument("--store", type=Path, default=Path("data/aircraft.json"))
    parser.add_argument("--country")
    parser.add_argument("--top")
    parser.add_argument("--registrations",
                        help="Полные названия через ;, например United States;Canada")
    parser.add_argument("--altitude-range", help="В метрах, например -50 - 15000; пусто — все")
    parser.add_argument("--delete-icao", help="Удалить только указанный ICAO24 из --store")
    parser.add_argument("--confirm-delete", action="store_true",
                        help="Подтвердить явное локальное удаление")
    args = parser.parse_args(argv)
    try:
        storage = JSONSaver(args.store)
        if args.delete_icao is not None:
            if (not args.confirm_delete or re.fullmatch(r"[0-9a-f]{6}", args.delete_icao) is None):
                raise ValueError("Для удаления нужен ICAO24 (6 hex символов) и --confirm-delete")
            if args.live or args.offline or args.bbox_file or args.nominatim_url:
                raise ValueError("Удаление и получение новых данных — отдельные команды")
            matches = [p for p in storage.get_aeroplanes() if p.icao24 == args.delete_icao]
            deleted = sum(storage.delete_aeroplane(p) for p in matches)
            print(f"Удалено: {deleted}")
            return 0
        if args.confirm_delete:
            raise ValueError("--confirm-delete требует --delete-icao")
        if args.offline:
            if args.live:
                raise ValueError("--offline нельзя сочетать с --live")
            api = SnapshotAPI(args.offline)
            print("ОФЛАЙН: сохраненный снимок, не актуальные данные. "
                  "Страна ввода не подтверждает географию этого файла.")
        elif args.live:
            if args.bbox_file:
                geocoder = SavedCountryLocator(args.bbox_file)
                print(f"Границы из файла {args.bbox_file}; это НЕ live-геокодирование.")
            else:
                geocoder = NominatimClient(args.nominatim_url or os.environ.get("NOMINATIM_URL"),
                                           cache_path=args.cache)
                print("Границы: явно настроенный разрешенный Nominatim endpoint или его кэш.")
            api = AeroplanesAPI(geocoder, OpenSkyClient(args.opensky_url))
            print("OpenSky: один анонимный запрос latest states; "
                  "без OAuth/BasicAuth, повторов и обходов.")
            print("Геоданные © OpenStreetMap contributors, ODbL: "
                  "https://www.openstreetmap.org/copyright")
            print("Bounding box — прямоугольник, а не точная государственная граница.")
        else:
            raise ConfigurationError("Выберите --offline FILE либо осознанно --live с "
                                     "--bbox-file FILE / своим --nominatim-url URL")
        return user_interaction(api, storage, country=args.country, top_n=args.top,
                                registrations=args.registrations,
                                altitude_range=args.altitude_range)
    except (TrackerError, ValueError, OSError) as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 2
    except (EOFError, KeyboardInterrupt):
        print("Ввод прерван; новые сетевые запросы не выполняются.", file=sys.stderr)
        return 130
