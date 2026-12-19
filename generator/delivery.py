import json
from datetime import datetime
from decimal import Decimal
from os import fsync
from time import monotonic, sleep
from uuid import UUID

from clickhouse_connect.driver.exceptions import DatabaseError, OperationalError


PICKEM_COLUMNS = ("pickem_id", "user_id", "timestamp", "stage")
FACT_COLUMNS = (
    "fact_id",
    "pickem_id",
    "team_id",
    "timestamp",
    "stage",
    "prediction_type",
    "team_odds_at_pick",
    "days_until_stage",
)


class StopRequested(Exception):
    pass


class Shutdown:
    def __init__(self):
        self.requested = False

    def request(self, *_):
        self.requested = True

    def is_set(self):
        return self.requested

    def wait(self, duration):
        deadline = monotonic() + duration
        while not self.requested:
            remaining = deadline - monotonic()
            if remaining <= 0:
                return False
            sleep(min(remaining, 0.2))
        return True


def retry(operation, stopped):
    delay = 1
    while True:
        try:
            return operation()
        except (OperationalError, DatabaseError) as error:
            if stopped.is_set():
                raise StopRequested from error
            print(f"ClickHouse недоступен. Повтор через {delay} сек.")
            if stopped.wait(delay):
                raise StopRequested from error
            delay = min(delay * 2, 15)


def restore_rows(path):
    pickems, facts = json.loads(path.read_text(encoding="utf-8"))
    pickems = [
        (UUID(pickem_id), user_id, datetime.fromisoformat(timestamp), stage)
        for pickem_id, user_id, timestamp, stage in pickems
    ]
    facts = [
        (UUID(fact_id), UUID(pickem_id), team_id, datetime.fromisoformat(timestamp), stage,
         prediction, Decimal(odds), days_until_stage)
        for fact_id, pickem_id, team_id, timestamp, stage, prediction, odds, days_until_stage in facts
    ]
    return pickems, facts


class BatchWriter:
    def __init__(self, client, directory, stopped):
        self.client = client
        self.directory = directory
        self.stopped = stopped

    def write(self, pickems, facts):
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.directory / f"{pickems[0][0]}.json"
        temporary = path.with_suffix(".tmp")
        with temporary.open("w", encoding="utf-8") as file:
            json.dump((pickems, facts), file, default=str)
            file.flush()
            fsync(file.fileno())
        temporary.replace(path)
        self.send(path, pickems, facts)

    def resume(self):
        for path in sorted(self.directory.glob("*.json")):
            if self.stopped.is_set():
                return
            try:
                pickems, facts = restore_rows(path)
            except FileNotFoundError:
                continue
            self.send(path, pickems, facts)
            print(f"Восстановлен батч {path.stem}. Пикемов: {len(pickems)}")

    def send(self, path, pickems, facts):
        settings = {
            "async_insert": 0,
            "deduplicate_insert": "enable",
            "insert_deduplication_token": path.stem,
        }
        retry(
            lambda: self.client.insert("pickem_facts", facts, column_names=FACT_COLUMNS, settings=settings),
            self.stopped,
        )
        retry(
            lambda: self.client.insert("pickems", pickems, column_names=PICKEM_COLUMNS, settings=settings),
            self.stopped,
        )
        path.unlink(missing_ok=True)
