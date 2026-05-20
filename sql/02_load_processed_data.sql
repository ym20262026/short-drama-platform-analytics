USE short_drama_analysis;

-- 执行前准备：
-- 1. 确认 MySQL 客户端和服务端允许 LOCAL INFILE。
-- 2. 如果你的 MySQL 不允许中文路径，建议把 data/processed/ 复制到英文路径后替换下方路径。
-- 3. 本文件对 True/False 布尔字段做了显式转换，避免 MySQL 把字符串布尔值错误转为 0。

SET FOREIGN_KEY_CHECKS = 0;

TRUNCATE TABLE fact_orders;
TRUNCATE TABLE fact_follows;
TRUNCATE TABLE fact_watch_logs;
TRUNCATE TABLE fact_exposure_logs;
TRUNCATE TABLE dim_recommend_positions;
TRUNCATE TABLE dim_episodes;
TRUNCATE TABLE dim_content;
TRUNCATE TABLE dim_users;

LOAD DATA LOCAL INFILE 'G:/数据分析实习路线/数分项目二/data/processed/dim_users.csv'
INTO TABLE dim_users
CHARACTER SET utf8mb4
FIELDS TERMINATED BY ',' ENCLOSED BY '"'
LINES TERMINATED BY '\n'
IGNORE 1 LINES
(user_id, gender, age, city_tier, device_type, signup_date, user_segment, @is_new_user)
SET is_new_user = CASE WHEN @is_new_user IN ('True', 'true', '1') THEN 1 ELSE 0 END;

LOAD DATA LOCAL INFILE 'G:/数据分析实习路线/数分项目二/data/processed/dim_content.csv'
INTO TABLE dim_content
CHARACTER SET utf8mb4
FIELDS TERMINATED BY ',' ENCLOSED BY '"'
LINES TERMINATED BY '\n'
IGNORE 1 LINES
(content_id, content_title, genre, content_format, episode_count, free_episode_count, release_date,
 production_level, cover_style, quality_score, hook_score, paywall_position);

LOAD DATA LOCAL INFILE 'G:/数据分析实习路线/数分项目二/data/processed/dim_episodes.csv'
INTO TABLE dim_episodes
CHARACTER SET utf8mb4
FIELDS TERMINATED BY ',' ENCLOSED BY '"'
LINES TERMINATED BY '\n'
IGNORE 1 LINES
(episode_id, content_id, episode_no, @is_free, duration_sec, @is_paywall_episode)
SET
    is_free = CASE WHEN @is_free IN ('True', 'true', '1') THEN 1 ELSE 0 END,
    is_paywall_episode = CASE WHEN @is_paywall_episode IN ('True', 'true', '1') THEN 1 ELSE 0 END;

LOAD DATA LOCAL INFILE 'G:/数据分析实习路线/数分项目二/data/processed/dim_recommend_positions.csv'
INTO TABLE dim_recommend_positions
CHARACTER SET utf8mb4
FIELDS TERMINATED BY ',' ENCLOSED BY '"'
LINES TERMINATED BY '\n'
IGNORE 1 LINES
(position_id, position_name, position_type, traffic_weight);

LOAD DATA LOCAL INFILE 'G:/数据分析实习路线/数分项目二/data/processed/fact_exposure_logs.csv'
INTO TABLE fact_exposure_logs
CHARACTER SET utf8mb4
FIELDS TERMINATED BY ',' ENCLOSED BY '"'
LINES TERMINATED BY '\n'
IGNORE 1 LINES
(exposure_id, user_id, content_id, position_id, exposure_time, @clicked, event_date)
SET clicked = CASE WHEN @clicked IN ('True', 'true', '1') THEN 1 ELSE 0 END;

LOAD DATA LOCAL INFILE 'G:/数据分析实习路线/数分项目二/data/processed/fact_watch_logs.csv'
INTO TABLE fact_watch_logs
CHARACTER SET utf8mb4
FIELDS TERMINATED BY ',' ENCLOSED BY '"'
LINES TERMINATED BY '\n'
IGNORE 1 LINES
(watch_id, exposure_id, user_id, content_id, episode_id, episode_no, start_time, watch_seconds,
 duration_sec, completion_rate, @is_completed, @is_free, event_date)
SET
    is_completed = CASE WHEN @is_completed IN ('True', 'true', '1') THEN 1 ELSE 0 END,
    is_free = CASE WHEN @is_free IN ('True', 'true', '1') THEN 1 ELSE 0 END;

LOAD DATA LOCAL INFILE 'G:/数据分析实习路线/数分项目二/data/processed/fact_follows.csv'
INTO TABLE fact_follows
CHARACTER SET utf8mb4
FIELDS TERMINATED BY ',' ENCLOSED BY '"'
LINES TERMINATED BY '\n'
IGNORE 1 LINES
(follow_id, user_id, content_id, follow_time, follow_source, event_date);

LOAD DATA LOCAL INFILE 'G:/数据分析实习路线/数分项目二/data/processed/fact_orders.csv'
INTO TABLE fact_orders
CHARACTER SET utf8mb4
FIELDS TERMINATED BY ',' ENCLOSED BY '"'
LINES TERMINATED BY '\n'
IGNORE 1 LINES
(order_id, user_id, content_id, episode_id, order_time, unlock_episode_count, unit_price,
 discount_type, payment_amount, event_date);

SET FOREIGN_KEY_CHECKS = 1;

-- 导入后快速核对行数
SELECT 'dim_users' AS table_name, COUNT(*) AS rows_count FROM dim_users
UNION ALL SELECT 'dim_content', COUNT(*) FROM dim_content
UNION ALL SELECT 'dim_episodes', COUNT(*) FROM dim_episodes
UNION ALL SELECT 'dim_recommend_positions', COUNT(*) FROM dim_recommend_positions
UNION ALL SELECT 'fact_exposure_logs', COUNT(*) FROM fact_exposure_logs
UNION ALL SELECT 'fact_watch_logs', COUNT(*) FROM fact_watch_logs
UNION ALL SELECT 'fact_follows', COUNT(*) FROM fact_follows
UNION ALL SELECT 'fact_orders', COUNT(*) FROM fact_orders;
