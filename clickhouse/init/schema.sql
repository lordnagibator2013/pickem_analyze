CREATE DATABASE IF NOT EXISTS pickem;
USE pickem;

CREATE TABLE IF NOT EXISTS users
(
    user_id UInt64,
    username String,
    premier_rating UInt16,
    region LowCardinality(String)
)
ENGINE = MergeTree
ORDER BY user_id;

CREATE TABLE IF NOT EXISTS teams
(
    team_id UInt16,
    team_name String,
    hltv_ranking UInt16
)
ENGINE = MergeTree
ORDER BY team_id;

CREATE TABLE IF NOT EXISTS pickems
(
    pickem_id UUID,
    user_id UInt64,
    timestamp DateTime64(3, 'UTC'),
    stage LowCardinality(String)
)
ENGINE = MergeTree
PARTITION BY toYYYYMM(timestamp)
ORDER BY (timestamp, pickem_id);

CREATE TABLE IF NOT EXISTS pickem_facts
(
    fact_id UUID,
    pickem_id UUID,
    team_id UInt16,
    timestamp DateTime64(3, 'UTC'),
    stage LowCardinality(String),
    prediction_type LowCardinality(String),
    team_odds_at_pick Decimal(5, 2),
    days_until_stage UInt16
)
ENGINE = MergeTree
PARTITION BY toYYYYMM(timestamp)
ORDER BY (pickem_id, team_id);

ALTER TABLE pickems MODIFY SETTING non_replicated_deduplication_window = 1000;
ALTER TABLE pickem_facts MODIFY SETTING non_replicated_deduplication_window = 1000;
