from datetime import UTC, datetime, timedelta
from decimal import Decimal
from math import isfinite, sin
from os import environ
from pathlib import Path
from random import Random
from signal import SIGINT, SIGTERM, signal
from time import monotonic
from uuid import uuid4

import clickhouse_connect

from delivery import BatchWriter, Shutdown, StopRequested, retry
from seasonality import city_zone, plan_batch


SLOTS_3_0 = 2
SLOTS_0_3 = 2
SLOTS_ADVANCE = 6
TOTAL_SLOTS = SLOTS_3_0 + SLOTS_0_3 + SLOTS_ADVANCE
BACKFILL_FLUSH_PICKEMS = 500


def load_catalog(client):
    users = client.query(
        "SELECT user_id, premier_rating, region FROM users ORDER BY user_id"
    ).result_rows
    teams = client.query(
        "SELECT team_id, hltv_ranking FROM teams ORDER BY hltv_ranking, team_id"
    ).result_rows
    if not users or len(teams) < TOTAL_SLOTS:
        raise RuntimeError(f"Нужны хотя бы один пользователь и {TOTAL_SLOTS} команд")
    return users, teams


def weighted_sample(items, weights, count, rng):
    pool = list(items)
    pool_weights = list(weights)
    chosen = []
    for _ in range(count):
        total = sum(pool_weights)
        if total <= 0:
            index = rng.randrange(len(pool))
        else:
            pick = rng.random() * total
            cumulative = 0.0
            index = len(pool) - 1
            for position, weight in enumerate(pool_weights):
                cumulative += weight
                if pick <= cumulative:
                    index = position
                    break
        chosen.append(pool.pop(index))
        pool_weights.pop(index)
    return chosen


def compute_odds(hltv_ranking, prediction_type, days_until_stage, timestamp, is_shock_team, rng):
    rank_norm = min(1.0, max(0.0, (hltv_ranking - 1) / 30.0))
    if prediction_type == "advance":
        base = 1.12 + 3.80 * (rank_norm ** 1.35)
    elif prediction_type == "3-0":
        base = 2.15 + 14.50 * (rank_norm ** 1.40)
    else:
        base = 1.45 + 11.50 * ((1.0 - rank_norm) ** 1.80)

    drift = 1.0 + 0.04 * sin(timestamp.timestamp() / 7200.0 + hltv_ranking)
    deadline_factor = 1.0 - 0.02 * (3 - min(3, days_until_stage))
    noise = max(0.82, min(1.20, rng.gauss(1.0, 0.045)))
    value = base * drift * deadline_factor * noise

    if is_shock_team:
        if prediction_type == "3-0":
            value *= 2.8
        elif prediction_type == "advance":
            value *= 2.2
        else:
            value *= 0.32

    clamped = min(45.0, max(1.05, value))
    return Decimal(f"{clamped:.2f}")


def select_teams(teams, premier_rating, shock_team_id, rng):
    skill = min(1.0, max(0.1, (premier_rating - 4000) / 22000.0))
    strengths = {team_id: 1.0 / (max(1, rank) ** 0.65) for team_id, rank in teams}

    remaining = list(teams)
    weights_3_0 = [
        (strengths[team_id] ** (1.2 + 2.2 * skill)) * (0.15 if team_id == shock_team_id else 1.0)
        for team_id, _ in remaining
    ]
    picked_3_0 = weighted_sample(remaining, weights_3_0, SLOTS_3_0, rng)
    picked_ids = {team_id for team_id, _ in picked_3_0}

    remaining = [team for team in remaining if team[0] not in picked_ids]
    weights_0_3 = [
        ((1.0 / strengths[team_id]) ** (1.0 + 2.0 * skill)) * (14.0 if team_id == shock_team_id else 1.0)
        for team_id, _ in remaining
    ]
    picked_0_3 = weighted_sample(remaining, weights_0_3, SLOTS_0_3, rng)
    picked_ids.update(team_id for team_id, _ in picked_0_3)

    remaining = [team for team in remaining if team[0] not in picked_ids]
    weights_advance = [
        (strengths[team_id] ** (0.8 + 1.4 * skill)) * (0.25 if team_id == shock_team_id else 1.0)
        for team_id, _ in remaining
    ]
    picked_advance = weighted_sample(remaining, weights_advance, SLOTS_ADVANCE, rng)

    return (
        [(team_id, rank, "3-0") for team_id, rank in picked_3_0]
        + [(team_id, rank, "advance") for team_id, rank in picked_advance]
        + [(team_id, rank, "0-3") for team_id, rank in picked_0_3]
    )


def make_pickem(user_id, premier_rating, teams, rng, timestamp, stage, days_until_stage, shock_team_id):
    pickem_id = uuid4()
    selections = select_teams(teams, premier_rating, shock_team_id, rng)
    facts = [
        (
            uuid4(),
            pickem_id,
            team_id,
            timestamp,
            stage,
            prediction_type,
            compute_odds(
                rank,
                prediction_type,
                days_until_stage,
                timestamp,
                team_id == shock_team_id,
                rng,
            ),
            days_until_stage,
        )
        for team_id, rank, prediction_type in selections
    ]
    return (pickem_id, user_id, timestamp, stage), facts


def make_batch(selected_users, teams, rng, timestamp, stage, days_until_stage, shock_team_id):
    pickems = []
    facts = []
    for user_id, premier_rating, _ in selected_users:
        pickem, predictions = make_pickem(
            user_id,
            premier_rating,
            teams,
            rng,
            timestamp,
            stage,
            days_until_stage,
            shock_team_id,
        )
        pickems.append(pickem)
        facts.extend(predictions)
    return pickems, facts


def write_demo_pickem(users, teams, writer, seed):
    rng = Random(seed)
    user_id, premier_rating, _ = users[0]
    pickem, facts = make_pickem(
        user_id,
        premier_rating,
        teams,
        rng,
        datetime.now(UTC),
        "stage_1",
        3,
        None,
    )
    writer.write([pickem], facts)
    print(f"Пикем {pickem[0]} записан. Прогнозов: {len(facts)}")


def run_backfill(client, users, teams, writer, stopped, size, interval, hours, step_seconds, seed):
    if hours <= 0:
        return
    existing = retry(
        lambda: client.query("SELECT count() FROM pickems").result_rows[0][0],
        stopped,
    )
    if existing > 0:
        print(f"История уже содержит пикемов: {existing}. Бэкфилл пропущен.")
        return

    user_zones = [city_zone(region) for _, _, region in users]
    top_team_ids = [team_id for team_id, _ in teams[:4]]
    rng = Random(seed + 1000)
    now = datetime.now(UTC)
    step = timedelta(seconds=step_seconds)
    effective_size = size * (step_seconds / interval)
    current = now - timedelta(hours=hours)
    end = now - step

    chunk_pickems = []
    chunk_facts = []
    total_pickems = 0
    total_facts = 0

    while current <= end and not stopped.is_set():
        selected, stage, days, _, shock_team_id = plan_batch(
            users,
            user_zones,
            effective_size,
            current,
            rng,
            top_team_ids,
        )
        if selected:
            pickems, facts = make_batch(selected, teams, rng, current, stage, days, shock_team_id)
            chunk_pickems.extend(pickems)
            chunk_facts.extend(facts)
            if len(chunk_pickems) >= BACKFILL_FLUSH_PICKEMS:
                writer.write(chunk_pickems, chunk_facts)
                total_pickems += len(chunk_pickems)
                total_facts += len(chunk_facts)
                chunk_pickems = []
                chunk_facts = []
        current += step

    if chunk_pickems and not stopped.is_set():
        writer.write(chunk_pickems, chunk_facts)
        total_pickems += len(chunk_pickems)
        total_facts += len(chunk_facts)

    print(f"Бэкфилл за {hours} ч завершён. Пикемов: {total_pickems}. Прогнозов: {total_facts}")


def run_stream(users, teams, writer, stopped, size, interval, seed):
    user_zones = [city_zone(region) for _, _, region in users]
    top_team_ids = [team_id for team_id, _ in teams[:4]]
    rng = Random(seed)
    while not stopped.is_set():
        deadline = monotonic() + interval
        timestamp = datetime.now(UTC)
        selected, stage, days, spike, shock_team_id = plan_batch(
            users,
            user_zones,
            size,
            timestamp,
            rng,
            top_team_ids,
        )
        if selected:
            pickems, facts = make_batch(selected, teams, rng, timestamp, stage, days, shock_team_id)
            writer.write(pickems, facts)
            print(f"Пикемов: {len(pickems)}. Прогнозов: {len(facts)}")
            if spike:
                print(f"Всплеск активности: {timestamp.isoformat()}, {stage}")
            if shock_team_id is not None:
                print(f"Аномалия коэффициентов для команды {shock_team_id}: {timestamp.isoformat()}")
        stopped.wait(max(0, deadline - monotonic()))


def connect():
    return clickhouse_connect.get_client(
        host=environ.get("CLICKHOUSE_HOST", "localhost"),
        port=int(environ.get("CLICKHOUSE_PORT", "8123")),
        database="pickem",
        username=environ["CLICKHOUSE_USER"],
        password=environ["CLICKHOUSE_PASSWORD"],
        connect_timeout=3,
        send_receive_timeout=10,
        query_retries=0,
    )


def main():
    mode = environ.get("GENERATOR_MODE", "demo")
    if mode not in ("demo", "stream"):
        raise ValueError("GENERATOR_MODE должен быть demo или stream")
    size = int(environ.get("GENERATOR_BATCH_SIZE", "2"))
    interval = float(environ.get("GENERATOR_INTERVAL_SECONDS", "2.0"))
    seed = int(environ.get("GENERATOR_SEED", "42"))
    backfill_hours = int(environ.get("GENERATOR_BACKFILL_HOURS", "48"))
    backfill_step = int(environ.get("GENERATOR_BACKFILL_STEP_SECONDS", "15"))
    if size < 1:
        raise ValueError("GENERATOR_BATCH_SIZE должен быть положительным целым числом")
    if not isfinite(interval) or interval <= 0:
        raise ValueError("GENERATOR_INTERVAL_SECONDS должен быть положительным числом")
    if backfill_hours < 0:
        raise ValueError("GENERATOR_BACKFILL_HOURS не может быть отрицательным")
    if backfill_step < 1:
        raise ValueError("GENERATOR_BACKFILL_STEP_SECONDS должен быть положительным целым числом")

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
            users, teams = retry(lambda: load_catalog(client), stopped)
            if stopped.is_set():
                return
            if mode == "stream":
                run_backfill(
                    client,
                    users,
                    teams,
                    writer,
                    stopped,
                    size,
                    interval,
                    backfill_hours,
                    backfill_step,
                    seed,
                )
                if stopped.is_set():
                    return
                run_stream(users, teams, writer, stopped, size, interval, seed)
            else:
                write_demo_pickem(users, teams, writer, seed)
        finally:
            client.close()
    except StopRequested:
        print("Генератор остановлен. Незавершённые батчи сохраняются для следующего запуска.")


if __name__ == "__main__":
    main()
