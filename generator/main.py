from datetime import UTC, datetime
from decimal import Decimal
from math import isfinite
from os import environ
from pathlib import Path
from random import Random
from signal import SIGINT, SIGTERM, signal
from time import monotonic
from uuid import uuid4

import clickhouse_connect

from delivery import BatchWriter, Shutdown, StopRequested, retry
from seasonality import city_zone, plan_batch


PREDICTION_TYPES = ("3-0", "advance", "0-3")
DEMO_ODDS = (Decimal("1.85"), Decimal("2.30"), Decimal("4.20"))


def load_catalog(client):
    users = client.query("SELECT user_id, region FROM users ORDER BY user_id").result_rows
    teams = client.query("SELECT team_id FROM teams ORDER BY team_id").result_rows
    if not users or len(teams) < len(PREDICTION_TYPES):
        raise RuntimeError("Нужны хотя бы один пользователь и три команды")
    return users, [team_id for (team_id,) in teams]


def make_pickem(user_id, team_ids, odds, timestamp, stage="stage_1", days_until_stage=3):
    pickem_id = uuid4()
    facts = [
        (uuid4(), pickem_id, team_id, timestamp, stage, prediction, team_odds, days_until_stage)
        for team_id, prediction, team_odds in zip(team_ids, PREDICTION_TYPES, odds, strict=True)
    ]
    return (pickem_id, user_id, timestamp, stage), facts


def make_batch(user_ids, team_ids, rng, timestamp, stage, days_until_stage):
    pickems = []
    facts = []
    for user_id in user_ids:
        chosen_teams = rng.sample(team_ids, len(PREDICTION_TYPES))
        odds = [Decimal(rng.randint(110, 650)).scaleb(-2) for _ in chosen_teams]
        pickem, predictions = make_pickem(user_id, chosen_teams, odds, timestamp, stage, days_until_stage)
        pickems.append(pickem)
        facts.extend(predictions)
    return pickems, facts


def write_demo_pickem(users, team_ids, writer):
    pickem, facts = make_pickem(users[0][0], team_ids[:len(DEMO_ODDS)], DEMO_ODDS, datetime.now(UTC))
    writer.write([pickem], facts)
    print(f"Пикем {pickem[0]} записан. Прогнозов: {len(facts)}")


def run_stream(users, team_ids, writer, stopped, size, interval, seed):
    user_ids = [user_id for user_id, _ in users]
    user_zones = [city_zone(region) for _, region in users]
    rng = Random(seed)
    while not stopped.is_set():
        deadline = monotonic() + interval
        timestamp = datetime.now(UTC)
        selected_users, stage, days, spike = plan_batch(user_ids, user_zones, size, timestamp, rng)
        if selected_users:
            pickems, facts = make_batch(selected_users, team_ids, rng, timestamp, stage, days)
            writer.write(pickems, facts)
            print(f"Пикемов: {len(pickems)}. Прогнозов: {len(facts)}")
            if spike:
                print(f"Всплеск активности: {timestamp.isoformat()}, {stage}")
        stopped.wait(max(0, deadline - monotonic()))


def connect():
    return clickhouse_connect.get_client(
        host=environ.get("CLICKHOUSE_HOST", "localhost"),
        port=int(environ.get("CLICKHOUSE_PORT", "8123")),
        database="pickem",
        username=environ["CLICKHOUSE_USER"],
        password=environ["CLICKHOUSE_PASSWORD"],
        connect_timeout=3,
        send_receive_timeout=5,
        query_retries=0,
    )


def main():
    mode = environ.get("GENERATOR_MODE", "demo")
    if mode not in ("demo", "stream"):
        raise ValueError("GENERATOR_MODE должен быть demo или stream")
    size = int(environ.get("GENERATOR_BATCH_SIZE", "5"))
    interval = float(environ.get("GENERATOR_INTERVAL_SECONDS", "1.5"))
    seed = int(environ.get("GENERATOR_SEED", "42"))
    if size < 1:
        raise ValueError("GENERATOR_BATCH_SIZE должен быть положительным целым числом")
    if not isfinite(interval) or interval <= 0:
        raise ValueError("GENERATOR_INTERVAL_SECONDS должен быть положительным числом")

    stopped = Shutdown()
    signal(SIGINT, stopped.request)
    signal(SIGTERM, stopped.request)
    directory = Path(environ.get("GENERATOR_STATE_DIR", ".generator-state"))

    try:
        client = retry(connect, stopped)
        try:
            if stopped.is_set():
                return
            writer = BatchWriter(client, directory, stopped)
            writer.resume()
            if stopped.is_set():
                return
            users, team_ids = retry(lambda: load_catalog(client), stopped)
            if stopped.is_set():
                return
            if mode == "stream":
                run_stream(users, team_ids, writer, stopped, size, interval, seed)
            else:
                write_demo_pickem(users, team_ids, writer)
        finally:
            client.close()
    except StopRequested:
        print("Генератор остановлен. Незавершённые батчи сохраняются для следующего запуска.")


if __name__ == "__main__":
    main()
