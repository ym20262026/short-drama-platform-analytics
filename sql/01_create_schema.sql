CREATE DATABASE IF NOT EXISTS short_drama_analysis DEFAULT CHARACTER SET utf8mb4;
USE short_drama_analysis;

DROP TABLE IF EXISTS fact_orders;
DROP TABLE IF EXISTS fact_follows;
DROP TABLE IF EXISTS fact_watch_logs;
DROP TABLE IF EXISTS fact_exposure_logs;
DROP TABLE IF EXISTS dim_recommend_positions;
DROP TABLE IF EXISTS dim_episodes;
DROP TABLE IF EXISTS dim_content;
DROP TABLE IF EXISTS dim_users;

CREATE TABLE dim_users (
    user_id BIGINT PRIMARY KEY,
    gender VARCHAR(20),
    age INT,
    city_tier VARCHAR(20),
    device_type VARCHAR(30),
    signup_date DATE,
    user_segment VARCHAR(30),
    is_new_user BOOLEAN
);

CREATE TABLE dim_content (
    content_id BIGINT PRIMARY KEY,
    content_title VARCHAR(100),
    genre VARCHAR(50),
    content_format VARCHAR(20),
    episode_count INT,
    free_episode_count INT,
    release_date DATE,
    production_level VARCHAR(10),
    cover_style VARCHAR(50),
    quality_score DECIMAL(6, 3),
    hook_score DECIMAL(6, 3),
    paywall_position INT
);

CREATE TABLE dim_episodes (
    episode_id VARCHAR(30) PRIMARY KEY,
    content_id BIGINT,
    episode_no INT,
    is_free BOOLEAN,
    duration_sec INT,
    is_paywall_episode BOOLEAN
);

CREATE TABLE dim_recommend_positions (
    position_id BIGINT PRIMARY KEY,
    position_name VARCHAR(50),
    position_type VARCHAR(50),
    traffic_weight DECIMAL(8, 4)
);

CREATE TABLE fact_exposure_logs (
    exposure_id BIGINT PRIMARY KEY,
    user_id BIGINT,
    content_id BIGINT,
    position_id BIGINT,
    exposure_time DATETIME,
    clicked BOOLEAN,
    event_date DATE
);

CREATE TABLE fact_watch_logs (
    watch_id BIGINT PRIMARY KEY,
    exposure_id BIGINT,
    user_id BIGINT,
    content_id BIGINT,
    episode_id VARCHAR(30),
    episode_no INT,
    start_time DATETIME,
    watch_seconds INT,
    duration_sec INT,
    completion_rate DECIMAL(8, 4),
    is_completed BOOLEAN,
    is_free BOOLEAN,
    event_date DATE
);

CREATE TABLE fact_follows (
    follow_id BIGINT PRIMARY KEY,
    user_id BIGINT,
    content_id BIGINT,
    follow_time DATETIME,
    follow_source VARCHAR(50),
    event_date DATE
);

CREATE TABLE fact_orders (
    order_id VARCHAR(30) PRIMARY KEY,
    user_id BIGINT,
    content_id BIGINT,
    episode_id VARCHAR(30),
    order_time DATETIME,
    unlock_episode_count INT,
    unit_price DECIMAL(8, 2),
    discount_type VARCHAR(50),
    payment_amount DECIMAL(10, 2),
    event_date DATE
);
