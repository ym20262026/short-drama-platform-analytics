from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"

RNG = np.random.default_rng(20260514)


def ensure_dirs() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)


def sigmoid(x: float | np.ndarray) -> float | np.ndarray:
    return 1 / (1 + np.exp(-x))


def make_users(n_users: int = 30000) -> pd.DataFrame:
    signup_dates = pd.to_datetime(RNG.choice(pd.date_range("2026-02-01", "2026-04-30"), size=n_users))
    device = RNG.choice(["Android", "iOS", "HarmonyOS"], size=n_users, p=[0.58, 0.31, 0.11])
    users = pd.DataFrame(
        {
            "user_id": np.arange(1, n_users + 1),
            "gender": RNG.choice(["F", "M", "Unknown"], size=n_users, p=[0.56, 0.40, 0.04]),
            "age": np.clip(RNG.normal(31, 9, size=n_users).round(), 16, 60).astype(int),
            "city_tier": RNG.choice(["Tier1", "Tier2", "Tier3", "Tier4"], size=n_users, p=[0.20, 0.33, 0.31, 0.16]),
            "device_type": device,
            "signup_date": signup_dates,
            "user_segment": RNG.choice(["新客", "浅层用户", "活跃用户", "付费潜力", "高价值用户"], size=n_users, p=[0.28, 0.32, 0.22, 0.13, 0.05]),
        }
    )
    users["is_new_user"] = users["signup_date"] >= pd.Timestamp("2026-04-01")
    return users


def make_content(n_content: int = 180) -> pd.DataFrame:
    genres = ["都市情感", "古装逆袭", "霸总甜宠", "悬疑推理", "家庭伦理", "职场成长", "玄幻修仙", "喜剧生活"]
    genre_probs = [0.18, 0.15, 0.18, 0.10, 0.12, 0.10, 0.10, 0.07]
    content = pd.DataFrame(
        {
            "content_id": np.arange(1, n_content + 1),
            "content_title": [f"短剧_{i:03d}" for i in range(1, n_content + 1)],
            "genre": RNG.choice(genres, size=n_content, p=genre_probs),
            "content_format": RNG.choice(["竖屏", "横屏"], size=n_content, p=[0.86, 0.14]),
            "episode_count": RNG.integers(24, 81, size=n_content),
            "free_episode_count": RNG.choice([3, 5, 8, 10, 12], size=n_content, p=[0.10, 0.34, 0.28, 0.18, 0.10]),
            "release_date": pd.to_datetime(RNG.choice(pd.date_range("2026-03-15", "2026-04-28"), size=n_content)),
            "production_level": RNG.choice(["S", "A", "B", "C"], size=n_content, p=[0.08, 0.22, 0.44, 0.26]),
            "cover_style": RNG.choice(["强情绪", "人物冲突", "悬念钩子", "甜宠氛围", "剧情反转"], size=n_content),
        }
    )

    genre_quality = {
        "都市情感": 0.20,
        "古装逆袭": 0.24,
        "霸总甜宠": 0.18,
        "悬疑推理": 0.30,
        "家庭伦理": 0.07,
        "职场成长": 0.04,
        "玄幻修仙": 0.12,
        "喜剧生活": 0.02,
    }
    level_quality = {"S": 0.42, "A": 0.25, "B": 0.03, "C": -0.18}
    content["quality_score"] = [
        round(np.clip(0.58 + genre_quality[g] + level_quality[l] + RNG.normal(0, 0.10), 0.20, 0.96), 3)
        for g, l in zip(content["genre"], content["production_level"], strict=True)
    ]
    content["hook_score"] = np.round(np.clip(RNG.beta(5, 3, size=n_content) + content["quality_score"] * 0.18, 0.20, 0.98), 3)
    content["paywall_position"] = np.minimum(content["free_episode_count"] + 1, content["episode_count"])
    return content


def make_episodes(content: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for row in content.itertuples(index=False):
        for episode_no in range(1, int(row.episode_count) + 1):
            rows.append(
                {
                    "episode_id": f"E{int(row.content_id):04d}_{episode_no:03d}",
                    "content_id": int(row.content_id),
                    "episode_no": episode_no,
                    "is_free": episode_no <= int(row.free_episode_count),
                    "duration_sec": int(np.clip(RNG.normal(96, 18), 45, 180)),
                    "is_paywall_episode": episode_no == int(row.paywall_position),
                }
            )
    return pd.DataFrame(rows)


def make_recommend_positions() -> pd.DataFrame:
    return pd.DataFrame(
        [
            (1, "首页推荐", "feed", 1.00),
            (2, "信息流", "feed", 0.84),
            (3, "热榜", "ranking", 1.18),
            (4, "搜索结果", "search", 0.72),
            (5, "追更提醒", "notification", 0.64),
            (6, "限免专区", "promotion", 0.90),
        ],
        columns=["position_id", "position_name", "position_type", "traffic_weight"],
    )


def make_exposure_logs(users: pd.DataFrame, content: pd.DataFrame, positions: pd.DataFrame, n_exposures: int = 240000) -> pd.DataFrame:
    user_ids = users["user_id"].to_numpy()
    position_ids = RNG.choice(positions["position_id"], size=n_exposures, p=[0.28, 0.33, 0.12, 0.11, 0.07, 0.09])

    age_days = (pd.Timestamp("2026-05-01") - content["release_date"]).dt.days.clip(lower=1)
    level_weight = content["production_level"].map({"S": 1.65, "A": 1.28, "B": 0.94, "C": 0.65})
    freshness_weight = np.exp(-age_days / 28)
    weights = (content["hook_score"] * 1.8 + content["quality_score"]) * level_weight * (0.45 + freshness_weight)
    weights = weights / weights.sum()
    content_ids = RNG.choice(content["content_id"], size=n_exposures, p=weights)

    exposure_time = pd.to_datetime("2026-04-01") + pd.to_timedelta(RNG.integers(0, 30 * 24 * 60, size=n_exposures), unit="m")
    exposure = pd.DataFrame(
        {
            "exposure_id": np.arange(1, n_exposures + 1),
            "user_id": RNG.choice(user_ids, size=n_exposures),
            "content_id": content_ids,
            "position_id": position_ids,
            "exposure_time": exposure_time,
        }
    )
    exposure = exposure.merge(content[["content_id", "hook_score", "quality_score", "genre", "free_episode_count"]], on="content_id", how="left")
    exposure = exposure.merge(positions[["position_id", "traffic_weight"]], on="position_id", how="left")

    base = -2.08 + 1.18 * exposure["hook_score"] + 0.42 * exposure["quality_score"] + np.log(exposure["traffic_weight"]) * 0.35
    genre_lift = exposure["genre"].map({"霸总甜宠": 0.10, "古装逆袭": 0.08, "悬疑推理": 0.05, "家庭伦理": -0.04}).fillna(0)
    exposure["clicked"] = RNG.random(n_exposures) < sigmoid(base + genre_lift)
    exposure = exposure.drop(columns=["hook_score", "quality_score", "genre", "free_episode_count", "traffic_weight"])

    duplicate_rows = exposure.sample(n=900, random_state=20260514)
    exposure_raw = pd.concat([exposure, duplicate_rows], ignore_index=True)
    missing_position = exposure_raw.sample(n=420, random_state=20260515).index
    exposure_raw.loc[missing_position, "position_id"] = np.nan
    bad_date = exposure_raw.sample(n=180, random_state=20260516).index
    exposure_raw.loc[bad_date, "exposure_time"] = pd.Timestamp("2026-06-01")
    return exposure_raw.sample(frac=1, random_state=20260517).reset_index(drop=True)


def make_watch_logs(exposure: pd.DataFrame, content: pd.DataFrame, episodes: pd.DataFrame) -> pd.DataFrame:
    clean_clicks = exposure.drop_duplicates("exposure_id").dropna(subset=["position_id"]).copy()
    clean_clicks["exposure_time"] = pd.to_datetime(clean_clicks["exposure_time"])
    clean_clicks = clean_clicks[clean_clicks["exposure_time"].between("2026-04-01", "2026-04-30 23:59:59")]
    clicks = clean_clicks[clean_clicks["clicked"]].copy()
    clicks = clicks.merge(content[["content_id", "quality_score", "hook_score", "free_episode_count", "episode_count"]], on="content_id", how="left")

    episode_lookup = episodes.set_index(["content_id", "episode_no"])
    watch_rows = []
    follow_rows = []
    order_rows = []
    watch_id = 1
    follow_id = 1
    order_id = 1

    segment_pay_lift = {"新客": -0.22, "浅层用户": -0.08, "活跃用户": 0.04, "付费潜力": 0.22, "高价值用户": 0.40}
    user_segments = make_user_segment_lookup()

    for row in clicks.itertuples(index=False):
        play_prob = sigmoid(-0.95 + 1.00 * row.quality_score + 0.35 * row.hook_score)
        if RNG.random() > play_prob:
            continue

        max_free = int(row.free_episode_count)
        quality = float(row.quality_score)
        episode_watch_count = int(np.clip(RNG.geometric(max(0.22, 0.58 - quality * 0.28)), 1, max_free + 4))
        episode_watch_count = min(episode_watch_count, int(row.episode_count))
        paid_unlock_happened = False
        followed = False
        current_time = pd.Timestamp(row.exposure_time) + pd.Timedelta(seconds=int(RNG.integers(5, 180)))

        for episode_no in range(1, episode_watch_count + 1):
            episode = episode_lookup.loc[(int(row.content_id), episode_no)]
            duration = int(episode["duration_sec"])
            completion_base = 0.54 + quality * 0.36 - max(0, episode_no - 1) * 0.018
            completion_rate = float(np.clip(RNG.normal(completion_base, 0.18), 0.05, 1.00))
            watch_seconds = int(max(3, duration * completion_rate))
            is_completed = completion_rate >= 0.85
            is_free = bool(episode["is_free"])

            watch_rows.append(
                {
                    "watch_id": watch_id,
                    "exposure_id": int(row.exposure_id),
                    "user_id": int(row.user_id),
                    "content_id": int(row.content_id),
                    "episode_id": episode["episode_id"],
                    "episode_no": episode_no,
                    "start_time": current_time,
                    "watch_seconds": watch_seconds,
                    "duration_sec": duration,
                    "completion_rate": round(completion_rate, 4),
                    "is_completed": is_completed,
                    "is_free": is_free,
                }
            )
            watch_id += 1
            current_time += pd.Timedelta(seconds=watch_seconds + int(RNG.integers(3, 45)))

            if episode_no >= 3 and not followed:
                follow_prob = sigmoid(-2.10 + quality * 2.15 + episode_no * 0.12 + (0.18 if is_completed else -0.08))
                if RNG.random() < follow_prob:
                    followed = True
                    follow_rows.append(
                        {
                            "follow_id": follow_id,
                            "user_id": int(row.user_id),
                            "content_id": int(row.content_id),
                            "follow_time": current_time,
                            "follow_source": "观看页",
                        }
                    )
                    follow_id += 1

            if episode_no > max_free and not paid_unlock_happened:
                user_segment = user_segments.get(int(row.user_id), "浅层用户")
                pay_prob = sigmoid(-2.15 + quality * 1.55 + segment_pay_lift[user_segment] + (0.36 if followed else -0.12) - max(0, max_free - 8) * 0.045)
                if RNG.random() < pay_prob:
                    unlock_count = int(RNG.choice([1, 3, 5, 10], p=[0.50, 0.28, 0.15, 0.07]))
                    unit_price = float(RNG.choice([0.9, 1.2, 1.5, 2.0], p=[0.22, 0.38, 0.30, 0.10]))
                    order_rows.append(
                        {
                            "order_id": f"O{order_id:07d}",
                            "user_id": int(row.user_id),
                            "content_id": int(row.content_id),
                            "episode_id": episode["episode_id"],
                            "order_time": current_time,
                            "unlock_episode_count": unlock_count,
                            "unit_price": unit_price,
                            "discount_type": RNG.choice(["无折扣", "限免券", "充值赠币", "首单优惠"], p=[0.55, 0.18, 0.17, 0.10]),
                            "payment_amount": round(unlock_count * unit_price * float(RNG.choice([1.0, 0.8, 0.7], p=[0.70, 0.20, 0.10])), 2),
                        }
                    )
                    order_id += 1
                    paid_unlock_happened = True

    return pd.DataFrame(watch_rows), pd.DataFrame(follow_rows), pd.DataFrame(order_rows)


_USER_SEGMENT_LOOKUP: dict[int, str] = {}


def make_user_segment_lookup() -> dict[int, str]:
    return _USER_SEGMENT_LOOKUP


def clean_exposures(raw_exposure: pd.DataFrame) -> pd.DataFrame:
    exposure = raw_exposure.copy()
    exposure["exposure_time"] = pd.to_datetime(exposure["exposure_time"], errors="coerce")
    exposure = exposure.dropna(subset=["exposure_id", "user_id", "content_id", "position_id", "exposure_time"])
    exposure = exposure.drop_duplicates("exposure_id")
    exposure = exposure[exposure["exposure_time"].between("2026-04-01", "2026-04-30 23:59:59")]
    exposure["user_id"] = exposure["user_id"].astype(int)
    exposure["content_id"] = exposure["content_id"].astype(int)
    exposure["position_id"] = exposure["position_id"].astype(int)
    exposure["clicked"] = exposure["clicked"].astype(bool)
    exposure["event_date"] = exposure["exposure_time"].dt.date
    return exposure.sort_values(["exposure_time", "exposure_id"]).reset_index(drop=True)


def main() -> None:
    ensure_dirs()
    users = make_users()
    content = make_content()
    episodes = make_episodes(content)
    positions = make_recommend_positions()

    global _USER_SEGMENT_LOOKUP
    _USER_SEGMENT_LOOKUP = dict(zip(users["user_id"], users["user_segment"], strict=True))

    raw_exposure = make_exposure_logs(users, content, positions)
    exposure = clean_exposures(raw_exposure)
    watch_logs, follows, orders = make_watch_logs(exposure, content, episodes)
    watch_logs["event_date"] = pd.to_datetime(watch_logs["start_time"]).dt.date
    follows["event_date"] = pd.to_datetime(follows["follow_time"]).dt.date if len(follows) else pd.Series(dtype=object)
    orders["event_date"] = pd.to_datetime(orders["order_time"]).dt.date if len(orders) else pd.Series(dtype=object)

    users.to_csv(RAW_DIR / "dim_users.csv", index=False, encoding="utf-8-sig")
    content.to_csv(RAW_DIR / "dim_content.csv", index=False, encoding="utf-8-sig")
    episodes.to_csv(RAW_DIR / "dim_episodes.csv", index=False, encoding="utf-8-sig")
    positions.to_csv(RAW_DIR / "dim_recommend_positions.csv", index=False, encoding="utf-8-sig")
    raw_exposure.to_csv(RAW_DIR / "fact_exposure_logs_raw.csv", index=False, encoding="utf-8-sig")

    users.to_csv(PROCESSED_DIR / "dim_users.csv", index=False, encoding="utf-8-sig")
    content.to_csv(PROCESSED_DIR / "dim_content.csv", index=False, encoding="utf-8-sig")
    episodes.to_csv(PROCESSED_DIR / "dim_episodes.csv", index=False, encoding="utf-8-sig")
    positions.to_csv(PROCESSED_DIR / "dim_recommend_positions.csv", index=False, encoding="utf-8-sig")
    exposure.to_csv(PROCESSED_DIR / "fact_exposure_logs.csv", index=False, encoding="utf-8-sig")
    watch_logs.to_csv(PROCESSED_DIR / "fact_watch_logs.csv", index=False, encoding="utf-8-sig")
    follows.to_csv(PROCESSED_DIR / "fact_follows.csv", index=False, encoding="utf-8-sig")
    orders.to_csv(PROCESSED_DIR / "fact_orders.csv", index=False, encoding="utf-8-sig")

    summary = pd.Series(
        {
            "raw_exposure_rows": len(raw_exposure),
            "clean_exposure_rows": len(exposure),
            "users": len(users),
            "contents": len(content),
            "episodes": len(episodes),
            "watch_rows": len(watch_logs),
            "follows": len(follows),
            "orders": len(orders),
        }
    )
    summary.to_csv(PROCESSED_DIR / "data_generation_summary.csv", header=["value"], encoding="utf-8-sig")
    print(summary.to_dict())


if __name__ == "__main__":
    main()
