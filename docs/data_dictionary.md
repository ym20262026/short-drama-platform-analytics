# 数据说明与字段字典

本项目模拟短剧内容平台 2026-04-01 至 2026-04-30 的用户曝光、点击、观看、追更和付费解锁行为。数据用于展示数据分析项目流程，不代表真实企业经营结果。

## 数据表

| 表名 | 类型 | 说明 |
| --- | --- | --- |
| `dim_users` | 维表 | 用户基础属性、设备、注册时间和用户分层 |
| `dim_content` | 维表 | 短剧内容属性、题材、形态、上线日期、免费集数 |
| `dim_episodes` | 维表 | 剧集集数、时长、是否免费、是否付费卡点 |
| `dim_recommend_positions` | 维表 | 推荐位和流量入口 |
| `fact_exposure_logs_raw` | 原始事实表 | 带少量重复、缺失和异常日期的曝光日志 |
| `fact_exposure_logs` | 事实表 | 清洗后的曝光与点击日志 |
| `fact_watch_logs` | 事实表 | 用户观看剧集日志 |
| `fact_follows` | 事实表 | 用户追更记录 |
| `fact_orders` | 事实表 | 付费解锁订单 |

## 核心口径

| 指标 | 计算方式 |
| --- | --- |
| CTR | 点击曝光数 / 总曝光数 |
| 播放转化率 | 播放曝光数 / 点击曝光数 |
| 完播率 | 有完播行为的曝光数 / 播放曝光数 |
| 追更率 | 用户-内容追更数 / 有完播行为的曝光数 |
| 付费率 | 付费用户数 / 活跃曝光用户数 |
| ARPU | GMV / 活跃曝光用户数 |
| ARPPU | GMV / 付费用户数 |

## 表关系

```mermaid
erDiagram
    dim_users ||--o{ fact_exposure_logs : user_id
    dim_users ||--o{ fact_watch_logs : user_id
    dim_users ||--o{ fact_follows : user_id
    dim_users ||--o{ fact_orders : user_id
    dim_content ||--o{ fact_exposure_logs : content_id
    dim_content ||--o{ fact_watch_logs : content_id
    dim_content ||--o{ fact_follows : content_id
    dim_content ||--o{ fact_orders : content_id
    dim_content ||--o{ dim_episodes : content_id
    dim_recommend_positions ||--o{ fact_exposure_logs : position_id
```

## 重点字段

### `dim_content`

| 字段 | 含义 |
| --- | --- |
| `content_id` | 短剧 ID |
| `genre` | 题材 |
| `content_format` | 竖屏或横屏 |
| `episode_count` | 总集数 |
| `free_episode_count` | 免费集数 |
| `release_date` | 上线日期 |
| `quality_score` | 模拟内容质量分 |
| `hook_score` | 模拟封面标题吸引力分 |
| `paywall_position` | 首个付费卡点集数 |

### `fact_exposure_logs`

| 字段 | 含义 |
| --- | --- |
| `exposure_id` | 曝光唯一 ID |
| `user_id` | 用户 ID |
| `content_id` | 短剧 ID |
| `position_id` | 推荐位 ID |
| `exposure_time` | 曝光时间 |
| `clicked` | 是否点击 |
| `event_date` | 日期 |

### `fact_watch_logs`

| 字段 | 含义 |
| --- | --- |
| `watch_id` | 观看日志 ID |
| `exposure_id` | 来源曝光 ID |
| `episode_id` | 剧集 ID |
| `episode_no` | 第几集 |
| `watch_seconds` | 观看秒数 |
| `duration_sec` | 剧集时长 |
| `completion_rate` | 本次观看完成度 |
| `is_completed` | 是否完播 |
| `is_free` | 是否免费集 |

### `fact_orders`

| 字段 | 含义 |
| --- | --- |
| `order_id` | 订单 ID |
| `user_id` | 用户 ID |
| `content_id` | 短剧 ID |
| `episode_id` | 触发解锁的剧集 |
| `unlock_episode_count` | 解锁集数 |
| `unit_price` | 单集价格 |
| `discount_type` | 优惠类型 |
| `payment_amount` | 实付金额 |
