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

CREATE TABLE IF NOT EXISTS pickems_per_minute
(
    minute DateTime('UTC'),
    stage LowCardinality(String),
    pickems_count UInt64
)
ENGINE = SummingMergeTree
PARTITION BY toYYYYMM(minute)
ORDER BY (stage, minute);

CREATE MATERIALIZED VIEW IF NOT EXISTS pickems_per_minute_mv
TO pickems_per_minute
AS
SELECT
    toStartOfMinute(timestamp) AS minute,
    stage,
    toUInt64(1) AS pickems_count
FROM pickems;

CREATE TABLE IF NOT EXISTS team_prediction_minute_stats
(
    minute DateTime('UTC'),
    stage LowCardinality(String),
    team_id UInt16,
    prediction_type LowCardinality(String),
    picks_count AggregateFunction(count, UUID),
    avg_odds AggregateFunction(avg, Float64),
    min_odds AggregateFunction(min, Decimal(5, 2)),
    max_odds AggregateFunction(max, Decimal(5, 2))
)
ENGINE = AggregatingMergeTree
PARTITION BY toYYYYMM(minute)
ORDER BY (stage, team_id, prediction_type, minute);

CREATE MATERIALIZED VIEW IF NOT EXISTS team_prediction_minute_stats_mv
TO team_prediction_minute_stats
AS
SELECT
    toStartOfMinute(timestamp) AS minute,
    stage,
    team_id,
    prediction_type,
    countState(fact_id) AS picks_count,
    avgState(toFloat64(team_odds_at_pick)) AS avg_odds,
    minState(team_odds_at_pick) AS min_odds,
    maxState(team_odds_at_pick) AS max_odds
FROM pickem_facts
GROUP BY minute, stage, team_id, prediction_type;

CREATE OR REPLACE VIEW team_prediction_minute_view AS
SELECT
    s.minute AS minute,
    s.stage AS stage,
    s.team_id AS team_id,
    t.team_name AS team_name,
    t.hltv_ranking AS hltv_ranking,
    s.prediction_type AS prediction_type,
    countMerge(s.picks_count) AS picks_count,
    round(avgMerge(s.avg_odds), 2) AS avg_odds,
    minMerge(s.min_odds) AS min_odds,
    maxMerge(s.max_odds) AS max_odds
FROM team_prediction_minute_stats AS s
JOIN teams AS t ON t.team_id = s.team_id
GROUP BY s.minute, s.stage, s.team_id, t.team_name, t.hltv_ranking, s.prediction_type;

CREATE OR REPLACE VIEW pickem_summary AS
SELECT
    p.pickem_id AS pickem_id,
    p.timestamp AS timestamp,
    p.stage AS stage,
    p.user_id AS user_id,
    u.username AS username,
    u.premier_rating AS premier_rating,
    u.region AS region,
    multiIf(
        u.premier_rating < 12000, 'low (<12k)',
        u.premier_rating < 20000, 'mid (12k-20k)',
        'high (20k+)'
    ) AS rating_tier,
    count(f.fact_id) AS picks_count,
    round(avg(toFloat64(f.team_odds_at_pick)), 2) AS avg_odds,
    max(f.team_odds_at_pick) AS max_odds,
    any(f.days_until_stage) AS days_until_stage
FROM pickems AS p
JOIN users AS u ON u.user_id = p.user_id
JOIN pickem_facts AS f ON f.pickem_id = p.pickem_id
GROUP BY p.pickem_id, p.timestamp, p.stage, p.user_id, u.username, u.premier_rating, u.region;
