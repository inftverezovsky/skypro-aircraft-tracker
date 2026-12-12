"""Консольный отчёт по выбранной стране."""
from .api import API, AeroplanesAPI
from .errors import StorageError, TrackerError
from .models import Aeroplane
from .query import filter_aircraft, parse_altitude_range, select_aircraft
from .storage import AircraftStorage, JSONSaver


def print_planes(planes: list[Aeroplane]) -> None:
    if not planes:
        print("Ничего не найдено.")
        return
    print("Позывной | Страна регистрации | Высота, м | Скорость, м/с")
    for plane in planes:
        height = plane.altitude if plane.altitude is not None else "нет данных"
        speed = plane.velocity if plane.velocity is not None else "нет данных"
        print(f"{plane.callsign or 'без позывного'} | {plane.origin_country} | {height} | {speed}")


def show_menu(planes: list[Aeroplane]) -> None:
    while True:
        print("\n1 — Топ по высоте\n2 — Страна регистрации\n3 — Диапазон высот\n0 — Выход")
        choice = input("Выберите пункт: ").strip()
        if choice == "0":
            return
        if choice == "1":
            try:
                count = int(input("Сколько самолётов показать? "))
                result = select_aircraft(planes, top_n=count)
            except ValueError:
                print("Введите целое число больше нуля.")
                continue
        elif choice == "2":
            print("Страны в выборке:", ", ".join(sorted({p.origin_country for p in planes})))
            names = input("Страны регистрации через запятую: ").split(",")
            countries = [name.strip() for name in names if name.strip()]
            if not countries:
                print("Укажите хотя бы одну страну.")
                continue
            result = filter_aircraft(planes, countries=countries)
        elif choice == "3":
            try:
                low, high = parse_altitude_range(input("Высота в метрах (например, 5000-9000): "))
            except ValueError as exc:
                print(exc)
                continue
            result = filter_aircraft(planes, minimum=low, maximum=high)
        else:
            print("Выберите 0, 1, 2 или 3.")
            continue
        print_planes(result)


def user_interaction(api: API, storage: AircraftStorage) -> None:
    country = input("Введите название страны: ").strip()
    while not country:
        country = input("Название не может быть пустым. Введите страну: ").strip()
    bounds = api.get_coordinates(country)
    planes = api.get_aeroplanes(bounds)
    storage.save_result(country, bounds, planes)
    planes = storage.get_aeroplanes()
    print(f"{country}. Самолётов: {len(planes)}. Результат записан в data/aircraft.json.")
    print("Границы: © OpenStreetMap contributors (openstreetmap.org/copyright). Данные: OpenSky.")
    if planes:
        show_menu(planes)
    else:
        print("В этой области сейчас нет данных о самолётах.")


def main() -> int:
    try:
        user_interaction(AeroplanesAPI(), JSONSaver())
    except StorageError:
        print("Не удалось записать или прочитать data/aircraft.json. Проверьте папку data.")
        return 1
    except (TrackerError, ValueError) as exc:
        print(f"Ошибка: {exc}")
        return 1
    except (EOFError, KeyboardInterrupt):
        print("\nРабота завершена.")
    return 0
