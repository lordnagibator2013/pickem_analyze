from datetime import UTC, datetime, timedelta
from math import ceil, cos, tau
from zoneinfo import ZoneInfo


CITY_ZONES = {
    "Vladivostok": "Asia/Vladivostok",
    "Moscow": "Europe/Moscow",
    "Tokyo": "Asia/Tokyo",
    "New York": "America/New_York",
    "Berlin": "Europe/Berlin",
    "Warsaw": "Europe/Warsaw",
    "Stockholm": "Europe/Stockholm",
    "Sao Paulo": "America/Sao_Paulo",
}
FIRST_STAGE_START = datetime(2026, 1, 1, 0, tzinfo=UTC)
STAGE_INTERVAL = timedelta(days=3)
STAGES = ("stage_1", "stage_2", "stage_3")
SPIKE_PERIOD_MINUTES = 840
SPIKE_START_MINUTE = 600
SPIKE_DURATION_MINUTES = 20
SHOCK_PERIOD_MINUTES = 1200
SHOCK_START_MINUTE = 900
SHOCK_DURATION_MINUTES = 30


def city_zone(region):
    name = CITY_ZONES.get(region)
    return ZoneInfo(name) if name is not None else UTC


def daily_activity(timestamp, zone):
    local_time = timestamp.astimezone(zone)
    hour = local_time.hour + local_time.minute / 60
    evening_cycle = (1 + cos(tau * (hour - 20) / 24)) / 2
    return 0.15 + 1.45 * (evening_cycle ** 2.5)


def stage_activity(timestamp):
    elapsed = timestamp - FIRST_STAGE_START
    stage_index = max(0, elapsed // STAGE_INTERVAL)
    stage_end = FIRST_STAGE_START + (stage_index + 1) * STAGE_INTERVAL
    until_start = stage_end - timestamp
    days_until_stage = max(1, ceil(until_start / timedelta(days=1)))
    progress = 1.0 - min(1.0, until_start / STAGE_INTERVAL)
    return STAGES[stage_index % len(STAGES)], days_until_stage, 0.7 + 1.1 * (progress ** 1.5)


def anomaly_state(timestamp, top_team_ids, rng):
    minutes = int((timestamp - FIRST_STAGE_START).total_seconds() // 60)
    spike_offset = minutes % SPIKE_PERIOD_MINUTES
    scheduled_spike = SPIKE_START_MINUTE <= spike_offset < SPIKE_START_MINUTE + SPIKE_DURATION_MINUTES
    random_spike = rng.random() < 0.004
    spike = scheduled_spike or random_spike
    multiplier = 4.2 if scheduled_spike else (3.0 if random_spike else 1.0)

    shock_team_id = None
    shock_offset = minutes % SHOCK_PERIOD_MINUTES
    if top_team_ids and SHOCK_START_MINUTE <= shock_offset < SHOCK_START_MINUTE + SHOCK_DURATION_MINUTES:
        shock_team_id = top_team_ids[(minutes // SHOCK_PERIOD_MINUTES) % len(top_team_ids)]

    return spike, multiplier, shock_team_id


def plan_batch(users, user_zones, size, timestamp, rng, top_team_ids):
    stage, days, stage_weight = stage_activity(timestamp)
    weights = [daily_activity(timestamp, zone) for zone in user_zones]
    spike, multiplier, shock_team_id = anomaly_state(timestamp, top_team_ids, rng)
    expected = size * (sum(weights) / len(weights)) * stage_weight * multiplier
    count = int(expected + rng.random())
    selected = rng.choices(users, weights=weights, k=count) if count > 0 else []
    return selected, stage, days, spike, shock_team_id
