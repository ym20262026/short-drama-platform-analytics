USE short_drama_analysis;

-- 本文件用于展示 SQL 分析能力。
-- 重点原则：多个事实表不要直接明细 JOIN 后聚合，容易造成一对多放大。
-- 正确做法：先在各事实表内按分析粒度聚合，再 JOIN 汇总结果。

-- 1. 数据导入核对
SELECT 'dim_users' AS table_name, COUNT(*) AS rows_count FROM dim_users
UNION ALL SELECT 'dim_content', COUNT(*) FROM dim_content
UNION ALL SELECT 'dim_episodes', COUNT(*) FROM dim_episodes
UNION ALL SELECT 'dim_recommend_positions', COUNT(*) FROM dim_recommend_positions
UNION ALL SELECT 'fact_exposure_logs', COUNT(*) FROM fact_exposure_logs
UNION ALL SELECT 'fact_watch_logs', COUNT(*) FROM fact_watch_logs
UNION ALL SELECT 'fact_follows', COUNT(*) FROM fact_follows
UNION ALL SELECT 'fact_orders', COUNT(*) FROM fact_orders;

-- 2. 核心漏斗：曝光 -> 点击 -> 播放 -> 完播 -> 追更 -> 付费
WITH funnel AS (
    SELECT 1 AS step_order, '曝光' AS step_name, COUNT(*) AS cnt FROM fact_exposure_logs
    UNION ALL
    SELECT 2, '点击', SUM(clicked) FROM fact_exposure_logs
    UNION ALL
    SELECT 3, '播放', COUNT(DISTINCT exposure_id) FROM fact_watch_logs
    UNION ALL
    SELECT 4, '完播', COUNT(DISTINCT exposure_id) FROM fact_watch_logs WHERE is_completed = 1
    UNION ALL
    SELECT 5, '追更', COUNT(DISTINCT CONCAT(user_id, '-', content_id)) FROM fact_follows
    UNION ALL
    SELECT 6, '付费', COUNT(DISTINCT CONCAT(user_id, '-', content_id)) FROM fact_orders
)
SELECT
    step_order,
    step_name,
    cnt,
    ROUND(cnt / FIRST_VALUE(cnt) OVER (ORDER BY step_order), 4) AS overall_conversion_rate,
    ROUND(cnt / LAG(cnt) OVER (ORDER BY step_order), 4) AS step_conversion_rate,
    ROUND(1 - cnt / LAG(cnt) OVER (ORDER BY step_order), 4) AS step_loss_rate
FROM funnel
ORDER BY step_order;

-- 3. 核心 KPI：CTR、播放转化率、完播率、追更率、付费率、ARPU、ARPPU
WITH base AS (
    SELECT
        (SELECT COUNT(*) FROM fact_exposure_logs) AS exposures,
        (SELECT SUM(clicked) FROM fact_exposure_logs) AS clicks,
        (SELECT COUNT(DISTINCT user_id) FROM fact_exposure_logs) AS active_users,
        (SELECT COUNT(DISTINCT exposure_id) FROM fact_watch_logs) AS play_exposures,
        (SELECT COUNT(DISTINCT exposure_id) FROM fact_watch_logs WHERE is_completed = 1) AS completed_exposures,
        (SELECT COUNT(DISTINCT CONCAT(user_id, '-', content_id)) FROM fact_follows) AS follow_pairs,
        (SELECT COUNT(DISTINCT user_id) FROM fact_orders) AS paying_users,
        (SELECT ROUND(SUM(payment_amount), 2) FROM fact_orders) AS gmv
)
SELECT
    exposures,
    clicks,
    play_exposures,
    completed_exposures,
    follow_pairs,
    paying_users,
    gmv,
    ROUND(clicks / exposures, 4) AS ctr,
    ROUND(play_exposures / clicks, 4) AS play_conversion_rate,
    ROUND(completed_exposures / play_exposures, 4) AS completion_rate,
    ROUND(follow_pairs / completed_exposures, 4) AS follow_rate,
    ROUND(paying_users / active_users, 4) AS pay_rate,
    ROUND(gmv / active_users, 4) AS arpu,
    ROUND(gmv / paying_users, 4) AS arppu
FROM base;

-- 4. 每日核心指标：先按日期分别聚合，再合并，避免明细 JOIN 放大曝光和 GMV。
WITH exp_daily AS (
    SELECT
        event_date,
        COUNT(*) AS exposures,
        SUM(clicked) AS clicks,
        COUNT(DISTINCT user_id) AS uv
    FROM fact_exposure_logs
    GROUP BY event_date
),
watch_daily AS (
    SELECT
        event_date,
        COUNT(DISTINCT user_id) AS play_users,
        COUNT(DISTINCT exposure_id) AS play_exposures,
        SUM(is_completed) AS completed_episodes,
        SUM(watch_seconds) AS watch_seconds
    FROM fact_watch_logs
    GROUP BY event_date
),
follow_daily AS (
    SELECT
        event_date,
        COUNT(DISTINCT CONCAT(user_id, '-', content_id)) AS follow_pairs
    FROM fact_follows
    GROUP BY event_date
),
order_daily AS (
    SELECT
        event_date,
        COUNT(DISTINCT order_id) AS orders,
        COUNT(DISTINCT user_id) AS paying_users,
        SUM(payment_amount) AS gmv
    FROM fact_orders
    GROUP BY event_date
)
SELECT
    e.event_date,
    e.exposures,
    e.clicks,
    e.uv,
    COALESCE(w.play_users, 0) AS play_users,
    COALESCE(w.play_exposures, 0) AS play_exposures,
    COALESCE(f.follow_pairs, 0) AS follow_pairs,
    COALESCE(o.orders, 0) AS orders,
    COALESCE(o.paying_users, 0) AS paying_users,
    ROUND(COALESCE(o.gmv, 0), 2) AS gmv,
    ROUND(e.clicks / e.exposures, 4) AS ctr,
    ROUND(COALESCE(w.play_exposures, 0) / NULLIF(e.clicks, 0), 4) AS play_rate,
    ROUND(COALESCE(o.paying_users, 0) / NULLIF(e.uv, 0), 4) AS pay_rate,
    ROUND(COALESCE(o.gmv, 0) / NULLIF(e.uv, 0), 4) AS arpu
FROM exp_daily e
LEFT JOIN watch_daily w ON e.event_date = w.event_date
LEFT JOIN follow_daily f ON e.event_date = f.event_date
LEFT JOIN order_daily o ON e.event_date = o.event_date
ORDER BY e.event_date;

-- 5. 题材表现：按内容先聚合，再汇总到题材。
WITH exp AS (
    SELECT content_id, COUNT(*) AS exposures, SUM(clicked) AS clicks
    FROM fact_exposure_logs
    GROUP BY content_id
),
watch AS (
    SELECT
        content_id,
        COUNT(DISTINCT exposure_id) AS play_exposures,
        COUNT(DISTINCT user_id) AS watch_users,
        COUNT(DISTINCT CASE WHEN is_completed = 1 THEN exposure_id END) AS completed_exposures,
        SUM(is_completed) AS completed_episodes
    FROM fact_watch_logs
    GROUP BY content_id
),
follow AS (
    SELECT content_id, COUNT(DISTINCT user_id) AS follow_users
    FROM fact_follows
    GROUP BY content_id
),
pay AS (
    SELECT content_id, COUNT(DISTINCT user_id) AS paying_users, COUNT(*) AS orders, SUM(payment_amount) AS gmv
    FROM fact_orders
    GROUP BY content_id
),
content_metrics AS (
    SELECT
        c.content_id,
        c.genre,
        COALESCE(exp.exposures, 0) AS exposures,
        COALESCE(exp.clicks, 0) AS clicks,
        COALESCE(watch.play_exposures, 0) AS play_exposures,
        COALESCE(watch.watch_users, 0) AS watch_users,
        COALESCE(watch.completed_episodes, 0) AS completed_episodes,
        COALESCE(follow.follow_users, 0) AS follow_users,
        COALESCE(pay.paying_users, 0) AS paying_users,
        COALESCE(pay.orders, 0) AS orders,
        COALESCE(pay.gmv, 0) AS gmv
    FROM dim_content c
    LEFT JOIN exp ON c.content_id = exp.content_id
    LEFT JOIN watch ON c.content_id = watch.content_id
    LEFT JOIN follow ON c.content_id = follow.content_id
    LEFT JOIN pay ON c.content_id = pay.content_id
)
SELECT
    genre,
    COUNT(DISTINCT content_id) AS contents,
    SUM(exposures) AS exposures,
    SUM(clicks) AS clicks,
    SUM(play_exposures) AS play_exposures,
    SUM(watch_users) AS watch_users,
    SUM(follow_users) AS follow_users,
    SUM(paying_users) AS paying_users,
    SUM(orders) AS orders,
    ROUND(SUM(gmv), 2) AS gmv,
    ROUND(SUM(clicks) / NULLIF(SUM(exposures), 0), 4) AS ctr,
    ROUND(SUM(play_exposures) / NULLIF(SUM(clicks), 0), 4) AS play_rate,
    ROUND(SUM(follow_users) / NULLIF(SUM(watch_users), 0), 4) AS follow_rate,
    ROUND(SUM(paying_users) / NULLIF(SUM(watch_users), 0), 4) AS pay_rate
FROM content_metrics
GROUP BY genre
ORDER BY gmv DESC;

-- 6. 推荐位表现
WITH exp AS (
    SELECT
        position_id,
        COUNT(*) AS exposures,
        SUM(clicked) AS clicks,
        COUNT(DISTINCT user_id) AS uv
    FROM fact_exposure_logs
    GROUP BY position_id
),
watch AS (
    SELECT
        e.position_id,
        COUNT(DISTINCT w.exposure_id) AS play_exposures
    FROM fact_watch_logs w
    JOIN fact_exposure_logs e ON w.exposure_id = e.exposure_id
    GROUP BY e.position_id
),
pay AS (
    SELECT
        e.position_id,
        COUNT(DISTINCT o.user_id) AS paying_users,
        SUM(o.payment_amount) AS gmv
    FROM fact_orders o
    JOIN (
        SELECT DISTINCT user_id, content_id, position_id
        FROM fact_exposure_logs
        WHERE clicked = 1
    ) e ON o.user_id = e.user_id AND o.content_id = e.content_id
    GROUP BY e.position_id
)
SELECT
    p.position_name,
    COALESCE(exp.exposures, 0) AS exposures,
    COALESCE(exp.clicks, 0) AS clicks,
    COALESCE(watch.play_exposures, 0) AS play_exposures,
    COALESCE(pay.paying_users, 0) AS paying_users,
    ROUND(COALESCE(pay.gmv, 0), 2) AS gmv,
    ROUND(COALESCE(exp.clicks, 0) / NULLIF(exp.exposures, 0), 4) AS ctr,
    ROUND(COALESCE(watch.play_exposures, 0) / NULLIF(exp.clicks, 0), 4) AS play_rate,
    ROUND(COALESCE(pay.paying_users, 0) / NULLIF(exp.uv, 0), 4) AS pay_rate
FROM dim_recommend_positions p
LEFT JOIN exp ON p.position_id = exp.position_id
LEFT JOIN watch ON p.position_id = watch.position_id
LEFT JOIN pay ON p.position_id = pay.position_id
ORDER BY gmv DESC;

-- 7. 单剧表现 Top20
WITH exp AS (
    SELECT content_id, COUNT(*) AS exposures, SUM(clicked) AS clicks
    FROM fact_exposure_logs
    GROUP BY content_id
),
watch AS (
    SELECT
        content_id,
        COUNT(DISTINCT exposure_id) AS play_exposures,
        COUNT(DISTINCT user_id) AS watch_users,
        COUNT(DISTINCT CASE WHEN is_completed = 1 THEN exposure_id END) AS completed_exposures
    FROM fact_watch_logs
    GROUP BY content_id
),
follow AS (
    SELECT content_id, COUNT(DISTINCT user_id) AS follow_users
    FROM fact_follows
    GROUP BY content_id
),
pay AS (
    SELECT content_id, COUNT(DISTINCT user_id) AS paying_users, COUNT(*) AS orders, SUM(payment_amount) AS gmv
    FROM fact_orders
    GROUP BY content_id
)
SELECT
    c.content_id,
    c.content_title,
    c.genre,
    c.content_format,
    COALESCE(exp.exposures, 0) AS exposures,
    COALESCE(exp.clicks, 0) AS clicks,
    ROUND(COALESCE(exp.clicks, 0) / NULLIF(exp.exposures, 0), 4) AS ctr,
    COALESCE(watch.play_exposures, 0) AS play_exposures,
    ROUND(COALESCE(watch.completed_exposures, 0) / NULLIF(watch.play_exposures, 0), 4) AS completion_rate,
    COALESCE(follow.follow_users, 0) AS follow_users,
    COALESCE(pay.paying_users, 0) AS paying_users,
    ROUND(COALESCE(pay.paying_users, 0) / NULLIF(watch.watch_users, 0), 4) AS pay_rate,
    COALESCE(pay.orders, 0) AS orders,
    ROUND(COALESCE(pay.gmv, 0), 2) AS gmv
FROM dim_content c
LEFT JOIN exp ON c.content_id = exp.content_id
LEFT JOIN watch ON c.content_id = watch.content_id
LEFT JOIN follow ON c.content_id = follow.content_id
LEFT JOIN pay ON c.content_id = pay.content_id
ORDER BY gmv DESC
LIMIT 20;

-- 8. 问题内容识别：高曝光低完播、高完播低曝光、高追更低付费
WITH exp AS (
    SELECT content_id, COUNT(*) AS exposures, SUM(clicked) AS clicks
    FROM fact_exposure_logs
    GROUP BY content_id
),
watch AS (
    SELECT
        content_id,
        COUNT(DISTINCT exposure_id) AS play_exposures,
        COUNT(DISTINCT user_id) AS watch_users,
        COUNT(DISTINCT CASE WHEN is_completed = 1 THEN exposure_id END) AS completed_exposures
    FROM fact_watch_logs
    GROUP BY content_id
),
follow AS (
    SELECT content_id, COUNT(DISTINCT user_id) AS follow_users
    FROM fact_follows
    GROUP BY content_id
),
pay AS (
    SELECT content_id, COUNT(DISTINCT user_id) AS paying_users
    FROM fact_orders
    GROUP BY content_id
),
metrics AS (
    SELECT
        c.content_id,
        c.content_title,
        c.genre,
        COALESCE(exp.exposures, 0) AS exposures,
        ROUND(COALESCE(watch.completed_exposures, 0) / NULLIF(watch.play_exposures, 0), 4) AS completion_rate,
        ROUND(COALESCE(follow.follow_users, 0) / NULLIF(watch.watch_users, 0), 4) AS follow_rate,
        ROUND(COALESCE(pay.paying_users, 0) / NULLIF(watch.watch_users, 0), 4) AS pay_rate
    FROM dim_content c
    LEFT JOIN exp ON c.content_id = exp.content_id
    LEFT JOIN watch ON c.content_id = watch.content_id
    LEFT JOIN follow ON c.content_id = follow.content_id
    LEFT JOIN pay ON c.content_id = pay.content_id
),
thresholds AS (
    SELECT
        AVG(exposures) AS avg_exposures,
        AVG(completion_rate) AS avg_completion_rate,
        AVG(follow_rate) AS avg_follow_rate,
        AVG(pay_rate) AS avg_pay_rate
    FROM metrics
)
SELECT
    m.*,
    CASE
        WHEN m.exposures >= t.avg_exposures AND m.completion_rate < t.avg_completion_rate THEN '高曝光低完播'
        WHEN m.exposures < t.avg_exposures AND m.completion_rate >= t.avg_completion_rate THEN '高完播低曝光'
        WHEN m.follow_rate >= t.avg_follow_rate AND m.pay_rate < t.avg_pay_rate THEN '高追更低付费'
        ELSE '持续观察'
    END AS problem_type
FROM metrics m
CROSS JOIN thresholds t
WHERE
    (m.exposures >= t.avg_exposures AND m.completion_rate < t.avg_completion_rate)
    OR (m.exposures < t.avg_exposures AND m.completion_rate >= t.avg_completion_rate)
    OR (m.follow_rate >= t.avg_follow_rate AND m.pay_rate < t.avg_pay_rate)
ORDER BY problem_type, exposures DESC;

-- 9. 用户分层表现
WITH active AS (
    SELECT user_id, COUNT(*) AS exposures, SUM(clicked) AS clicks
    FROM fact_exposure_logs
    GROUP BY user_id
),
watch AS (
    SELECT
        user_id,
        COUNT(DISTINCT exposure_id) AS play_exposures,
        COUNT(*) AS watched_episodes,
        AVG(completion_rate) AS avg_completion
    FROM fact_watch_logs
    GROUP BY user_id
),
pay AS (
    SELECT
        user_id,
        COUNT(*) AS orders,
        SUM(payment_amount) AS gmv
    FROM fact_orders
    GROUP BY user_id
)
SELECT
    u.user_segment,
    COUNT(DISTINCT u.user_id) AS users,
    COUNT(DISTINCT active.user_id) AS active_users,
    COUNT(DISTINCT watch.user_id) AS watch_users,
    COUNT(DISTINCT pay.user_id) AS paying_users,
    SUM(COALESCE(pay.orders, 0)) AS orders,
    ROUND(SUM(COALESCE(pay.gmv, 0)), 2) AS gmv,
    ROUND(COUNT(DISTINCT pay.user_id) / NULLIF(COUNT(DISTINCT active.user_id), 0), 4) AS pay_rate,
    ROUND(SUM(COALESCE(pay.gmv, 0)) / NULLIF(COUNT(DISTINCT active.user_id), 0), 4) AS arpu
FROM dim_users u
LEFT JOIN active ON u.user_id = active.user_id
LEFT JOIN watch ON u.user_id = watch.user_id
LEFT JOIN pay ON u.user_id = pay.user_id
GROUP BY u.user_segment
ORDER BY gmv DESC;

-- 10. 免费集数与付费表现
WITH watch AS (
    SELECT content_id, COUNT(DISTINCT user_id) AS watch_users, AVG(completion_rate) AS avg_completion
    FROM fact_watch_logs
    GROUP BY content_id
),
pay AS (
    SELECT content_id, COUNT(DISTINCT user_id) AS paying_users, SUM(payment_amount) AS gmv
    FROM fact_orders
    GROUP BY content_id
)
SELECT
    c.free_episode_count,
    COUNT(DISTINCT c.content_id) AS contents,
    SUM(COALESCE(watch.watch_users, 0)) AS watch_users,
    SUM(COALESCE(pay.paying_users, 0)) AS paying_users,
    ROUND(SUM(COALESCE(pay.gmv, 0)), 2) AS gmv,
    ROUND(AVG(COALESCE(watch.avg_completion, 0)), 4) AS avg_completion,
    ROUND(SUM(COALESCE(pay.paying_users, 0)) / NULLIF(SUM(COALESCE(watch.watch_users, 0)), 0), 4) AS pay_rate,
    ROUND(SUM(COALESCE(pay.gmv, 0)) / COUNT(DISTINCT c.content_id), 4) AS gmv_per_content
FROM dim_content c
LEFT JOIN watch ON c.content_id = watch.content_id
LEFT JOIN pay ON c.content_id = pay.content_id
GROUP BY c.free_episode_count
ORDER BY c.free_episode_count;

-- 11. 优惠类型表现
SELECT
    discount_type,
    COUNT(DISTINCT order_id) AS orders,
    COUNT(DISTINCT user_id) AS paying_users,
    ROUND(SUM(payment_amount), 2) AS gmv,
    ROUND(AVG(payment_amount), 4) AS avg_order_amount,
    ROUND(AVG(unlock_episode_count), 4) AS avg_unlock_episodes,
    ROUND(SUM(payment_amount) / (SELECT SUM(payment_amount) FROM fact_orders), 4) AS gmv_share
FROM fact_orders
GROUP BY discount_type
ORDER BY gmv DESC;

-- 12. 追更未付费召回池
WITH follow_pairs AS (
    SELECT DISTINCT user_id, content_id
    FROM fact_follows
),
paid_pairs AS (
    SELECT DISTINCT user_id, content_id
    FROM fact_orders
)
SELECT
    COUNT(*) AS follow_pairs,
    SUM(CASE WHEN p.user_id IS NOT NULL THEN 1 ELSE 0 END) AS paid_after_follow_pairs,
    SUM(CASE WHEN p.user_id IS NULL THEN 1 ELSE 0 END) AS follow_unpaid_pairs,
    ROUND(SUM(CASE WHEN p.user_id IS NOT NULL THEN 1 ELSE 0 END) / COUNT(*), 4) AS follow_to_pay_rate
FROM follow_pairs f
LEFT JOIN paid_pairs p ON f.user_id = p.user_id AND f.content_id = p.content_id;
