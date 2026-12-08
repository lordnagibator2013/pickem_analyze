from datetime import UTC, datetime, timedelta
from math import ceil, cos, tau
from zoneinfo import ZoneInfo


CITY_ZONES = {
    "Vladivostok": "Asia/Vladivostok",
    "Moscow": "Europe/Moscow",
    "Tokyo": "Asia/Tokyo",
    "New York": "America/New_York",
}
FIRST_STAGE_START = datetime(2026, 12, 10, 12, tzinfo=UTC)
STAGE_INTERVAL = timedelta(days=3)
STAGES = ("stage_1", "stage_2", "stage_3")


def city_zone(region):
    name = CITY_ZONES.get(region)
    return ZoneInfo(name) if name is not None else UTC


def daily_activity(timestamp, zone):
    local_time = timestamp.astimezone(zone)
    hour = local_time.hour + local_time.minute / 60
    evening_cycle = (1 + cos(tau * (hour - 20) / 24)) / 2
    return 0.25 + 1.3 * evening_cycle ** 3


def stage_activity(timestamp):
    stage_number = max(0, (timestamp - FIRST_STAGE_START) // STAGE_INTERVAL + 1)
    until_start = FIRST_STAGE_START + stage_number * STAGE_INTERVAL - timestamp
    days_until_start = ceil(until_start / timedelta(days=1))
    progress = 1 - min(1, until_start / STAGE_INTERVAL)
    return STAGES[stage_number % len(STAGES)], days_until_start, 0.8 + 0.8 * progress


def plan_batch(user_ids, user_zones, size, timestamp, rng):
    stage, days, stage_weight = stage_activity(timestamp)
    weights = [daily_activity(timestamp, zone) for zone in user_zones]
    expected = size * (sum(weights) / len(weights)) * stage_weight
    spike = rng.random() < 0.004
    if spike:
        expected *= 3
    count = int(expected + rng.random())
    return rng.choices(user_ids, weights=weights, k=count), stage, days, spike
