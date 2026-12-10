# End-to-end система сбора и анализа потоковых данных: CS2 Major Pick'Em

Потоковая система генерации, хранения, real-time агрегации и аналитики прогнозов (пикемов) на матчи мейджора по CS2.

## Архитектура

```mermaid
flowchart LR
    GEN["Python Generator\n(backfill 48h + live stream 2s\nсезонность, аномалии, WAL/retry)"] -->|clickhouse-connect\nbatch insert| CH["ClickHouse\n(users, teams, pickems, pickem_facts)"]
    CH --> MV1["MV: pickems_per_minute\n(SummingMergeTree)"]
    CH --> MV2["MV: team_prediction_minute_stats\n(AggregatingMergeTree)"]
    CH --> V1["View: pickem_summary\n(пикем как целое)"]
    MV2 --> V2["View: team_prediction_minute_view"]
    MV1 --> SUP["Apache Superset\n(:8088, auto-init dashboard)"]
    V1 --> SUP
    V2 --> SUP
    PG["PostgreSQL\n(Superset metadata)"] --- SUP
    RD["Redis\n(Superset cache)"] --- SUP
    MV1 --> JUP["JupyterLab\n(:8888, notebook.ipynb)"]
    V1 --> JUP
    V2 --> JUP
```

## Схема БД ClickHouse (`pickem`)

Нормализованная схема позволяет анализировать как отдельные прогнозы, так и **пикем как целое** (10 уникальных команд на стадию: `2×3-0`, `6×advance`, `2×0-3`):

1. **`users`** (`MergeTree`, `ORDER BY user_id`) — справочник 36 игроков из 8 регионов (`user_id`, `username`, `premier_rating`, `region`).
2. **`teams`** (`MergeTree`, `ORDER BY team_id`) — справочник 16 команд мейджора (`team_id`, `team_name`, `hltv_ranking`).
3. **`pickems`** (`MergeTree`, `PARTITION BY toYYYYMM(timestamp)`) — заголовки пикемов (`pickem_id`, `user_id`, `timestamp`, `stage`).
4. **`pickem_facts`** (`MergeTree`, `PARTITION BY toYYYYMM(timestamp)`) — детали прогнозов (`fact_id`, `pickem_id`, `team_id`, `timestamp`, `stage`, `prediction_type`, `team_odds_at_pick`, `days_until_stage`).

Real-time агрегаты и представления ([schema.sql](clickhouse/init/schema.sql)):
- **`pickems_per_minute`** (`SummingMergeTree`) + `pickems_per_minute_mv` — число пикемов по минутам и стадиям.
- **`team_prediction_minute_stats`** (`AggregatingMergeTree`) + `team_prediction_minute_stats_mv` — агрегаты по командам и типам прогноза (`count`, `avg/min/max` кэфы).
- **`team_prediction_minute_view`** — объединение MV с названиями команд и рейтингом HLTV.
- **`pickem_summary`** — срез «пикем как целое» (средний/максимальный риск пикема, уровень `premier_rating`, регион).

## Быстрый запуск одной командой

Открой Docker Desktop и в корне репозитория выполни:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose up --build -d
```

При первом старте автоматически:
- создаются таблицы, Materialized Views и справочники в ClickHouse;
- генератор наполняет историю за последние 48 часов (с сезонностью и аномалиями) и сразу переходит в бесконечный live-поток каждые 2 секунды;
- `superset-init` выполняет миграции Postgres, создаёт администратора, подключает ClickHouse (`clickhouse-connect`) и разворачивает дашборд с 5 графиками и 3 интерактивными фильтрами;
- запускается JupyterLab с готовым [jupyter/notebook.ipynb](jupyter/notebook.ipynb).

## Сервисы, порты и дефолтные креды (из `.env.example`)

| Сервис | URL | Логин / Токен | Пароль |
| --- | --- | --- | --- |
| **Apache Superset** | `http://127.0.0.1:8088/superset/dashboard/cs2-pickem-analytics/` | `admin` | `admin` |
| **JupyterLab** | `http://127.0.0.1:8888` | токен: `pickem_jupyter` | — |
| **ClickHouse Web UI (Play)** | `http://127.0.0.1:8123/play` | `pickem` | `pickem_dev` |
| **ClickHouse HTTP API** | `http://127.0.0.1:8123` | `pickem` | `pickem_dev` |

## Проверка сохранности данных после перезапуска

Все stateful-сервисы используют именованные тома (`clickhouse_data`, `generator_state`, `superset_postgres_data`):

```powershell
docker compose down
docker compose up -d
docker compose logs --tail=15 generator
```

После перезапуска данные ClickHouse, дашборд Superset и состояние генератора сохраняются; повторный бэкфилл автоматически пропускается.

## Дашборд Apache Superset

Дашборд содержит 5 визуализаций (2 KPI, временной ряд из Materialized View, разбивку по регионам и уровню `premier_rating`, таблицу Топ-15 команд из Materialized View), автообновление каждые 10 сек и 3 интерактивных фильтра (`Стадия мейджора`, `Регион игрока`, `Период времени`):

![Superset Dashboard](docs/superset_dashboard.png)

## Графики и анализ из Jupyter Notebook

Полный анализ находится в [jupyter/notebook.ipynb](jupyter/notebook.ipynb):

### 1. Поток пикемов и обнаруженные всплески трафика (Materialized View)
![Jupyter Traffic Spikes](docs/jupyter_traffic_spikes.png)

### 2. Анализ «пикема как целого» и суточная сезонность по часовым поясам
![Jupyter Whole Pickem and Timezones](docs/jupyter_whole_pickem.png)

### 3. Обнаруженные аномалии коэффициентов у топ-команд HLTV
![Jupyter Odds Anomalies](docs/jupyter_odds_anomalies.png)
