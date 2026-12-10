USE pickem;

INSERT INTO users (user_id, username, premier_rating, region)
SELECT user_id, username, premier_rating, region
FROM VALUES(
    'user_id UInt64, username String, premier_rating UInt16, region String',
    (1, 'demo_player', 15000, 'Vladivostok'),
    (2, 'moscow_player', 17500, 'Moscow'),
    (3, 'tokyo_player', 16500, 'Tokyo'),
    (4, 'new_york_player', 19000, 'New York'),
    (5, 'awp_krasnov', 24500, 'Moscow'),
    (6, 'mirage_enjoyer', 8200, 'Moscow'),
    (7, 'flash_assist', 13400, 'Moscow'),
    (8, 'clutch_ivan', 21800, 'Moscow'),
    (9, 'silver_dream', 5400, 'Moscow'),
    (10, 'dima_eco', 11200, 'Vladivostok'),
    (11, 'pacific_entry', 19800, 'Vladivostok'),
    (12, 'far_east_igl', 25600, 'Vladivostok'),
    (13, 'berlin_lurker', 22400, 'Berlin'),
    (14, 'de_nuke_fan', 14800, 'Berlin'),
    (15, 'kaiser_headshot', 9100, 'Berlin'),
    (16, 'fritz_smoke', 18300, 'Berlin'),
    (17, 'hans_eco', 6300, 'Berlin'),
    (18, 'warsaw_sniper', 26100, 'Warsaw'),
    (19, 'pasha_spirit', 16200, 'Warsaw'),
    (20, 'kurwa_rushb', 7400, 'Warsaw'),
    (21, 'polska_clutch', 20500, 'Warsaw'),
    (22, 'krakow_anchor', 12900, 'Warsaw'),
    (23, 'nordic_aim', 27400, 'Stockholm'),
    (24, 'swede_support', 18900, 'Stockholm'),
    (25, 'ikea_wallbang', 10600, 'Stockholm'),
    (26, 'fika_entry', 15100, 'Stockholm'),
    (27, 'shibuya_tap', 21100, 'Tokyo'),
    (28, 'na_smoke_criminal', 12400, 'New York'),
    (29, 'brooklyn_deagle', 23700, 'New York'),
    (30, 'br_major_hype', 17800, 'Sao Paulo'),
    (31, 'favela_flick', 9800, 'Sao Paulo'),
    (32, 'paulista_igl', 24900, 'Sao Paulo'),
    (33, 'queens_silver', 6800, 'New York'),
    (34, 'bronx_rush', 9400, 'New York'),
    (35, 'akiba_eco', 7900, 'Tokyo'),
    (36, 'osaka_silver', 5800, 'Tokyo')
)
WHERE user_id NOT IN (SELECT user_id FROM users);

INSERT INTO teams (team_id, team_name, hltv_ranking)
SELECT team_id, team_name, hltv_ranking
FROM VALUES(
    'team_id UInt16, team_name String, hltv_ranking UInt16',
    (1, 'Vitality', 1),
    (2, 'NAVI', 8),
    (3, 'FaZe', 14),
    (4, 'Spirit', 2),
    (5, 'MOUZ', 3),
    (6, 'G2', 4),
    (7, 'The MongolZ', 5),
    (8, 'Eternal Fire', 6),
    (9, 'Aurora', 7),
    (10, 'Liquid', 10),
    (11, 'Virtus.pro', 12),
    (12, 'Astralis', 16),
    (13, 'FURIA', 18),
    (14, 'Complexity', 21),
    (15, 'paiN', 25),
    (16, 'FlyQuest', 31)
)
WHERE team_id NOT IN (SELECT team_id FROM teams);
