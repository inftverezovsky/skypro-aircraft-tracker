# Источники

Проверены 7 декабря 2026 года по официальной документации. Политика и OpenSky REST прочитаны из сохранённых HTTP 200 документов; Nominatim Search получен напрямую. Учебные исходники и сырые сетевые ответы сохранены отдельно от публикуемого проекта.

[1] Ограничения публичного геокодера: vehicle tracking, идентифицирующий User-Agent, кэширование и ограничения частоты.

[2] OpenSky: индексы полей, единицы измерения, anonymous latest states и OAuth2 для авторизации.

[3] Nominatim Search: structured `country`, `format=jsonv2`, `limit=1`, `featureType=country`.

`examples/canada-bbox.json` содержит минимальную выдержку из приложенного к заданию ответа Nominatim: значения `name`, `addresstype`, `boundingbox` и `licence` сохранены без изменений. Это старый учебный географический пример, а не свежая выгрузка. Атрибуция: © OpenStreetMap contributors, ODbL 1.0.

## Sources

[1] https://operations.osmfoundation.org/policies/nominatim
[2] https://openskynetwork.github.io/opensky-api/rest.html
[3] https://nominatim.org/release-docs/develop/api/Search
