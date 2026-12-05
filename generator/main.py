from datetime import UTC, datetime
from decimal import Decimal
from os import environ
from uuid import uuid4

import clickhouse_connect


def write_demo_pickem(client):
    users = client.query("SELECT user_id FROM users ORDER BY user_id LIMIT 1").result_rows
    teams = client.query("SELECT team_id FROM teams ORDER BY team_id LIMIT 3").result_rows
    if not users or len(teams) != 3:
        raise RuntimeError("Для тестового пикема нужны один пользователь и три команды")

    pickem_id = uuid4()
    timestamp = datetime.now(UTC)
    stage = "stage_1"
    days_until_stage = 3
    predictions = (
        ("3-0", Decimal("1.85")),
        ("advance", Decimal("2.30")),
        ("0-3", Decimal("4.20")),
    )
    facts = [
        (uuid4(), pickem_id, team_id, timestamp, stage, prediction, odds, days_until_stage)
        for (team_id,), (prediction, odds) in zip(teams, predictions, strict=True)
    ]

    client.insert(
        "pickems",
        [(pickem_id, users[0][0], timestamp, stage)],
        column_names=("pickem_id", "user_id", "timestamp", "stage"),
    )
    client.insert(
        "pickem_facts",
        facts,
        column_names=(
            "fact_id",
            "pickem_id",
            "team_id",
            "timestamp",
            "stage",
            "prediction_type",
            "team_odds_at_pick",
            "days_until_stage",
        ),
    )
    print(f"Пикем {pickem_id} записан. Прогнозов: {len(facts)}")


def main():
    client = clickhouse_connect.get_client(
        host=environ.get("CLICKHOUSE_HOST", "localhost"),
        port=int(environ.get("CLICKHOUSE_PORT", "8123")),
        database="pickem",
        username=environ["CLICKHOUSE_USER"],
        password=environ["CLICKHOUSE_PASSWORD"],
    )
    try:
        write_demo_pickem(client)
    finally:
        client.close()


if __name__ == "__main__":
    main()
