USE pickem;

INSERT INTO users (user_id, username, premier_rating, region)
SELECT user_id, username, premier_rating, region
FROM VALUES(
    'user_id UInt64, username String, premier_rating UInt16, region String',
    (1, 'demo_player', 15000, 'Vladivostok'),
    (2, 'moscow_player', 17500, 'Moscow'),
    (3, 'tokyo_player', 16500, 'Tokyo'),
    (4, 'new_york_player', 19000, 'New York')
)
WHERE user_id NOT IN (SELECT user_id FROM users);

INSERT INTO teams (team_id, team_name, hltv_ranking)
SELECT team_id, team_name, hltv_ranking
FROM VALUES(
    'team_id UInt16, team_name String, hltv_ranking UInt16',
    (1, 'Vitality', 1),
    (2, 'NAVI', 8),
    (3, 'FaZe', 14)
)
WHERE team_id NOT IN (SELECT team_id FROM teams);
