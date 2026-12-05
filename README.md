# Аналитика пикемов CS2

Python-генератор записывает пикемы на стадии мейджора в ClickHouse. В `pickems` хранится заголовок пикема, в `pickem_facts` — прогнозы на отдельные команды. Записи связаны по `pickem_id`.

## Запуск тестового батча

Открой Docker Desktop. В PowerShell из папки проекта выполни:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose up --build -d
docker compose wait generator
docker compose logs generator
```

Копировать `.env.example` нужно один раз. В локальной конфигурации ClickHouse доступен на `127.0.0.1:8123` с логином `pickem` и паролем `pickem_dev`.

Генератор записывает один пикем с тремя прогнозами, выводит его ID и завершает работу. Команды, места в рейтинге и коэффициенты в этом батче служат для проверки записи. Повторный батч можно запустить командой `docker compose run --rm generator`.

## Проверка в ClickHouse

```powershell
docker compose exec clickhouse sh -c 'clickhouse-client --user "$CLICKHOUSE_USER" --password "$CLICKHOUSE_PASSWORD" --database pickem'
```

Запрос покажет три прогноза из последнего пикема:

```sql
SELECT p.pickem_id AS pickem_id, u.username, p.stage AS stage, t.team_name,
       f.prediction_type, f.team_odds_at_pick, f.days_until_stage
FROM pickems AS p
JOIN users AS u ON u.user_id = p.user_id
JOIN pickem_facts AS f ON f.pickem_id = p.pickem_id
JOIN teams AS t ON t.team_id = f.team_id
WHERE p.pickem_id = (
    SELECT pickem_id FROM pickems ORDER BY timestamp DESC, pickem_id DESC LIMIT 1
)
ORDER BY f.team_id;
```

`docker compose down` останавливает сервисы. Данные ClickHouse хранятся в именованном томе `clickhouse_data`.
