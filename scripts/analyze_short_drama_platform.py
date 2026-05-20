from __future__ import annotations

from pathlib import Path

import importlib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
DATA_DIR = ROOT / "data" / "processed"
TABLE_DIR = ROOT / "outputs" / "tables"
CHART_DIR = ROOT / "outputs" / "charts"
DOC_DIR = ROOT / "docs"


def ensure_dirs() -> None:
    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    CHART_DIR.mkdir(parents=True, exist_ok=True)
    DOC_DIR.mkdir(parents=True, exist_ok=True)


def load_data() -> dict[str, pd.DataFrame]:
    return {
        "users": pd.read_csv(DATA_DIR / "dim_users.csv", parse_dates=["signup_date"]),
        "content": pd.read_csv(DATA_DIR / "dim_content.csv", parse_dates=["release_date"]),
        "episodes": pd.read_csv(DATA_DIR / "dim_episodes.csv"),
        "positions": pd.read_csv(DATA_DIR / "dim_recommend_positions.csv"),
        "exposure": pd.read_csv(DATA_DIR / "fact_exposure_logs.csv", parse_dates=["exposure_time", "event_date"]),
        "watch": pd.read_csv(DATA_DIR / "fact_watch_logs.csv", parse_dates=["start_time", "event_date"]),
        "follows": pd.read_csv(DATA_DIR / "fact_follows.csv", parse_dates=["follow_time", "event_date"]),
        "orders": pd.read_csv(DATA_DIR / "fact_orders.csv", parse_dates=["order_time", "event_date"]),
        "raw_exposure": pd.read_csv(RAW_DIR / "fact_exposure_logs_raw.csv", parse_dates=["exposure_time"]),
        "summary": pd.read_csv(DATA_DIR / "data_generation_summary.csv", index_col=0)["value"],
    }


def build_funnel(data: dict[str, pd.DataFrame]) -> pd.DataFrame:
    exposure = data["exposure"]
    watch = data["watch"]
    follows = data["follows"]
    orders = data["orders"]

    played_exposures = watch["exposure_id"].nunique()
    completed_exposures = watch.loc[watch["is_completed"], "exposure_id"].nunique()
    followed_pairs = follows[["user_id", "content_id"]].drop_duplicates()
    paid_pairs = orders[["user_id", "content_id"]].drop_duplicates()

    steps = pd.DataFrame(
        {
            "step_order": [1, 2, 3, 4, 5, 6],
            "step_name": ["曝光", "点击", "播放", "完播", "追更", "付费"],
            "users": [
                exposure["user_id"].nunique(),
                exposure.loc[exposure["clicked"], "user_id"].nunique(),
                watch["user_id"].nunique(),
                watch.loc[watch["is_completed"], "user_id"].nunique(),
                followed_pairs["user_id"].nunique(),
                paid_pairs["user_id"].nunique(),
            ],
            "events_or_pairs": [
                len(exposure),
                int(exposure["clicked"].sum()),
                played_exposures,
                completed_exposures,
                len(followed_pairs),
                len(paid_pairs),
            ],
        }
    )
    steps["overall_conversion_rate"] = steps["events_or_pairs"] / steps.loc[0, "events_or_pairs"]
    steps["previous_events"] = steps["events_or_pairs"].shift(1)
    steps["step_conversion_rate"] = steps["events_or_pairs"] / steps["previous_events"]
    steps["step_loss_rate"] = 1 - steps["step_conversion_rate"]
    steps.loc[steps["step_order"] == 1, ["step_conversion_rate", "step_loss_rate"]] = np.nan
    return steps


def build_core_metrics(data: dict[str, pd.DataFrame], funnel: pd.DataFrame) -> pd.DataFrame:
    exposure = data["exposure"]
    watch = data["watch"]
    orders = data["orders"]
    users = data["users"]

    active_users = exposure["user_id"].nunique()
    paying_users = orders["user_id"].nunique()
    gmv = orders["payment_amount"].sum()
    metrics = pd.DataFrame(
        [
            ("曝光量", len(exposure)),
            ("点击量", int(exposure["clicked"].sum())),
            ("播放用户数", watch["user_id"].nunique()),
            ("付费用户数", paying_users),
            ("GMV", round(gmv, 2)),
            ("CTR", exposure["clicked"].mean()),
            ("播放转化率", funnel.loc[funnel["step_name"] == "播放", "step_conversion_rate"].iloc[0]),
            ("完播率", funnel.loc[funnel["step_name"] == "完播", "step_conversion_rate"].iloc[0]),
            ("追更率", funnel.loc[funnel["step_name"] == "追更", "step_conversion_rate"].iloc[0]),
            ("付费率", paying_users / active_users),
            ("ARPU", gmv / active_users),
            ("ARPPU", gmv / paying_users),
            ("新用户占比", users["is_new_user"].mean()),
        ],
        columns=["metric", "value"],
    )
    return metrics


def build_daily_metrics(data: dict[str, pd.DataFrame]) -> pd.DataFrame:
    exposure = data["exposure"].assign(event_date=lambda df: df["exposure_time"].dt.normalize())
    watch = data["watch"].assign(event_date=lambda df: df["start_time"].dt.normalize())
    follows = data["follows"].assign(event_date=lambda df: df["follow_time"].dt.normalize())
    orders = data["orders"].assign(event_date=lambda df: df["order_time"].dt.normalize())

    daily = exposure.groupby("event_date", as_index=False).agg(exposures=("exposure_id", "count"), clicks=("clicked", "sum"), uv=("user_id", "nunique"))
    completed_exposures = (
        watch.loc[watch["is_completed"]]
        .groupby("event_date", as_index=False)
        .agg(completed_exposures=("exposure_id", "nunique"))
    )
    played = (
        watch.groupby("event_date", as_index=False)
        .agg(
            play_users=("user_id", "nunique"),
            play_exposures=("exposure_id", "nunique"),
            completed_plays=("is_completed", "sum"),
            watch_seconds=("watch_seconds", "sum"),
        )
        .merge(completed_exposures, on="event_date", how="left")
    )
    follow_pairs = follows.drop_duplicates(["event_date", "user_id", "content_id"])
    follow_daily = (
        follow_pairs.groupby("event_date", as_index=False)
        .agg(
            follows=("content_id", "count"),
            follow_pairs=("content_id", "count"),
            follow_users=("user_id", "nunique"),
        )
    )
    order_daily = orders.groupby("event_date", as_index=False).agg(orders=("order_id", "nunique"), paying_users=("user_id", "nunique"), gmv=("payment_amount", "sum"))
    daily = daily.merge(played, on="event_date", how="left").merge(follow_daily, on="event_date", how="left").merge(order_daily, on="event_date", how="left").fillna(0)
    daily["ctr"] = daily["clicks"] / daily["exposures"]
    daily["play_rate"] = daily["play_exposures"] / daily["clicks"]
    daily["completion_rate"] = daily["completed_exposures"] / daily["play_exposures"].replace(0, np.nan)
    daily["follow_rate"] = daily["follow_pairs"] / daily["completed_exposures"].replace(0, np.nan)
    daily["follow_to_pay_rate"] = daily["paying_users"] / daily["follow_pairs"].replace(0, np.nan)
    daily["pay_rate"] = daily["paying_users"] / daily["uv"]
    daily["arpu"] = daily["gmv"] / daily["uv"]
    return daily


def content_performance(data: dict[str, pd.DataFrame]) -> pd.DataFrame:
    content = data["content"]
    exposure = data["exposure"]
    watch = data["watch"]
    follows = data["follows"]
    orders = data["orders"]

    exp = exposure.groupby("content_id", as_index=False).agg(exposures=("exposure_id", "count"), clicks=("clicked", "sum"), exposure_users=("user_id", "nunique"))
    completed_exposures = (
        watch.loc[watch["is_completed"]]
        .groupby("content_id", as_index=False)
        .agg(completed_exposures=("exposure_id", "nunique"))
    )
    play = (
        watch.groupby("content_id", as_index=False)
        .agg(
            play_exposures=("exposure_id", "nunique"),
            watch_users=("user_id", "nunique"),
            completed_episodes=("is_completed", "sum"),
            watch_seconds=("watch_seconds", "sum"),
        )
        .merge(completed_exposures, on="content_id", how="left")
    )
    follow = follows.groupby("content_id", as_index=False).agg(follow_users=("user_id", "nunique"), follows=("follow_id", "count"))
    pay = orders.groupby("content_id", as_index=False).agg(paying_users=("user_id", "nunique"), orders=("order_id", "nunique"), gmv=("payment_amount", "sum"))

    result = content.merge(exp, on="content_id", how="left").merge(play, on="content_id", how="left").merge(follow, on="content_id", how="left").merge(pay, on="content_id", how="left")
    result = result.fillna({"exposures": 0, "clicks": 0, "exposure_users": 0, "play_exposures": 0, "watch_users": 0, "completed_exposures": 0, "completed_episodes": 0, "watch_seconds": 0, "follow_users": 0, "follows": 0, "paying_users": 0, "orders": 0, "gmv": 0})
    result["ctr"] = result["clicks"] / result["exposures"].replace(0, np.nan)
    result["play_rate"] = result["play_exposures"] / result["clicks"].replace(0, np.nan)
    result["completion_rate"] = result["completed_exposures"] / result["play_exposures"].replace(0, np.nan)
    result["follow_rate"] = result["follow_users"] / result["watch_users"].replace(0, np.nan)
    result["pay_rate"] = result["paying_users"] / result["watch_users"].replace(0, np.nan)
    result["arppu"] = result["gmv"] / result["paying_users"].replace(0, np.nan)
    result["online_days"] = (pd.Timestamp("2026-05-01") - result["release_date"]).dt.days
    return result.sort_values("gmv", ascending=False)


def content_problem_tags(performance: pd.DataFrame) -> pd.DataFrame:
    df = performance.copy()
    exposure_high = df["exposures"].quantile(0.70)
    exposure_low = df["exposures"].quantile(0.35)
    complete_high = df["completion_rate"].quantile(0.70)
    complete_low = df["completion_rate"].quantile(0.35)
    follow_high = df["follow_rate"].quantile(0.70)
    pay_low = df["pay_rate"].quantile(0.35)

    conditions = [
        (df["exposures"] >= exposure_high) & (df["completion_rate"] <= complete_low),
        (df["exposures"] <= exposure_low) & (df["completion_rate"] >= complete_high),
        (df["follow_rate"] >= follow_high) & (df["pay_rate"] <= pay_low),
    ]
    choices = ["高曝光低完播", "高完播低曝光", "高追更低付费"]
    df["problem_type"] = np.select(conditions, choices, default="正常观察")
    df["suggestion"] = np.select(
        conditions,
        [
            "优先检查封面标题与正片匹配度，减少标题党流量浪费",
            "增加推荐流量和热榜曝光，验证放量后的转化稳定性",
            "测试免费集数、限免券和付费卡点，降低追更到解锁阻力",
        ],
        default="维持监控",
    )
    return df[df["problem_type"] != "正常观察"].sort_values(["problem_type", "exposures"], ascending=[True, False])


def dimension_breakdowns(data: dict[str, pd.DataFrame], performance: pd.DataFrame) -> dict[str, pd.DataFrame]:
    positions = data["positions"]
    exposure = data["exposure"]
    users = data["users"]
    watch = data["watch"]
    orders = data["orders"]

    position_exp = exposure.merge(positions, on="position_id", how="left").groupby(["position_id", "position_name"], as_index=False).agg(exposures=("exposure_id", "count"), clicks=("clicked", "sum"), uv=("user_id", "nunique"))
    position_watch = watch.merge(exposure[["exposure_id", "position_id"]], on="exposure_id", how="left").groupby("position_id", as_index=False).agg(play_exposures=("exposure_id", "nunique"), completed=("is_completed", "sum"))
    position_order = orders.merge(exposure.loc[exposure["clicked"], ["user_id", "content_id", "position_id"]].drop_duplicates(["user_id", "content_id"]), on=["user_id", "content_id"], how="left").groupby("position_id", as_index=False).agg(paying_users=("user_id", "nunique"), gmv=("payment_amount", "sum"))
    position_summary = position_exp.merge(position_watch, on="position_id", how="left").merge(position_order, on="position_id", how="left").fillna(0)
    position_summary["ctr"] = position_summary["clicks"] / position_summary["exposures"]
    position_summary["play_rate"] = position_summary["play_exposures"] / position_summary["clicks"].replace(0, np.nan)
    position_summary["pay_rate"] = position_summary["paying_users"] / position_summary["uv"].replace(0, np.nan)

    genre_summary = performance.groupby("genre", as_index=False).agg(contents=("content_id", "nunique"), exposures=("exposures", "sum"), clicks=("clicks", "sum"), play_exposures=("play_exposures", "sum"), watch_users=("watch_users", "sum"), follow_users=("follow_users", "sum"), paying_users=("paying_users", "sum"), gmv=("gmv", "sum"))
    genre_summary["ctr"] = genre_summary["clicks"] / genre_summary["exposures"]
    genre_summary["play_rate"] = genre_summary["play_exposures"] / genre_summary["clicks"].replace(0, np.nan)
    genre_summary["follow_rate"] = genre_summary["follow_users"] / genre_summary["watch_users"].replace(0, np.nan)
    genre_summary["pay_rate"] = genre_summary["paying_users"] / genre_summary["watch_users"].replace(0, np.nan)

    content_with_cycle = performance.copy()
    content_with_cycle["release_cycle"] = pd.cut(content_with_cycle["online_days"], bins=[0, 7, 14, 30, 60], labels=["上线7天内", "上线8-14天", "上线15-30天", "上线31天以上"], include_lowest=True)
    cycle_summary = content_with_cycle.groupby("release_cycle", observed=False, as_index=False).agg(contents=("content_id", "nunique"), exposures=("exposures", "sum"), play_exposures=("play_exposures", "sum"), paying_users=("paying_users", "sum"), gmv=("gmv", "sum"))
    cycle_summary["gmv_per_content"] = cycle_summary["gmv"] / cycle_summary["contents"]

    user_watch = watch.merge(users[["user_id", "user_segment", "city_tier", "device_type", "is_new_user"]], on="user_id", how="left")
    user_order = orders.merge(users[["user_id", "user_segment"]], on="user_id", how="left")
    user_segment_summary = user_watch.groupby("user_segment", as_index=False).agg(watch_users=("user_id", "nunique"), play_exposures=("exposure_id", "nunique"), avg_completion=("completion_rate", "mean"))
    pay_by_segment = user_order.groupby("user_segment", as_index=False).agg(paying_users=("user_id", "nunique"), orders=("order_id", "nunique"), gmv=("payment_amount", "sum"))
    user_segment_summary = user_segment_summary.merge(pay_by_segment, on="user_segment", how="left").fillna(0)
    user_segment_summary["pay_rate"] = user_segment_summary["paying_users"] / user_segment_summary["watch_users"]
    user_segment_summary["arpu"] = user_segment_summary["gmv"] / user_segment_summary["watch_users"]

    return {
        "position_summary": position_summary.sort_values("gmv", ascending=False),
        "genre_summary": genre_summary.sort_values("gmv", ascending=False),
        "release_cycle_summary": cycle_summary,
        "user_segment_summary": user_segment_summary.sort_values("gmv", ascending=False),
    }


def user_profile_tables(data: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    users = data["users"]
    exposure = data["exposure"]
    watch = data["watch"]
    orders = data["orders"]

    active_users = exposure[["user_id"]].drop_duplicates()
    watch_users = watch.groupby("user_id", as_index=False).agg(
        play_exposures=("exposure_id", "nunique"),
        watched_episodes=("watch_id", "count"),
        completed_episodes=("is_completed", "sum"),
        watch_seconds=("watch_seconds", "sum"),
        avg_completion=("completion_rate", "mean"),
    )
    pay_users = orders.groupby("user_id", as_index=False).agg(
        orders=("order_id", "nunique"),
        gmv=("payment_amount", "sum"),
        unlock_episodes=("unlock_episode_count", "sum"),
    )
    profile = (
        users.merge(active_users.assign(is_active=1), on="user_id", how="left")
        .merge(watch_users, on="user_id", how="left")
        .merge(pay_users, on="user_id", how="left")
        .fillna(
            {
                "is_active": 0,
                "play_exposures": 0,
                "watched_episodes": 0,
                "completed_episodes": 0,
                "watch_seconds": 0,
                "orders": 0,
                "gmv": 0,
                "unlock_episodes": 0,
            }
        )
    )
    profile["age_group"] = pd.cut(
        profile["age"],
        bins=[0, 20, 25, 30, 35, 40, np.inf],
        labels=["20岁以下", "20-24岁", "25-29岁", "30-34岁", "35-39岁", "40岁及以上"],
        right=False,
    ).astype(str)
    profile["is_payer"] = profile["orders"] > 0
    profile["watch_minutes"] = profile["watch_seconds"] / 60

    dims = ["gender", "age_group", "city_tier", "device_type", "is_new_user", "user_segment"]
    tables: dict[str, pd.DataFrame] = {"user_profile_features": profile}
    for dim in dims:
        summary = profile.groupby(dim, dropna=False, as_index=False).agg(
            users=("user_id", "nunique"),
            active_users=("is_active", "sum"),
            watch_users=("play_exposures", lambda x: (x > 0).sum()),
            paying_users=("is_payer", "sum"),
            orders=("orders", "sum"),
            gmv=("gmv", "sum"),
            avg_watch_minutes=("watch_minutes", "mean"),
            avg_completion=("avg_completion", "mean"),
        )
        summary["active_rate"] = summary["active_users"] / summary["users"]
        summary["pay_rate"] = summary["paying_users"] / summary["active_users"].replace(0, np.nan)
        summary["arpu"] = summary["gmv"] / summary["active_users"].replace(0, np.nan)
        summary["arppu"] = summary["gmv"] / summary["paying_users"].replace(0, np.nan)
        tables[f"user_profile_by_{dim}"] = summary.sort_values("gmv", ascending=False)

    payer_profile = profile[profile["is_payer"]].copy()
    payer_profile["payer_value_segment"] = pd.qcut(
        payer_profile["gmv"].rank(method="first"),
        4,
        labels=["低付费", "中低付费", "中高付费", "高付费"],
    )
    tables["payer_value_segment"] = payer_profile.groupby("payer_value_segment", observed=False, as_index=False).agg(
        users=("user_id", "nunique"),
        avg_orders=("orders", "mean"),
        avg_gmv=("gmv", "mean"),
        total_gmv=("gmv", "sum"),
        avg_unlock_episodes=("unlock_episodes", "mean"),
        avg_watch_minutes=("watch_minutes", "mean"),
    )
    tables["payer_value_segment"]["gmv_share"] = tables["payer_value_segment"]["total_gmv"] / tables["payer_value_segment"]["total_gmv"].sum()
    return tables


def watch_depth_analysis(data: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    watch = data["watch"]
    content = data["content"]
    episodes = data["episodes"]
    orders = data["orders"]

    episode_curve = (
        watch.groupby("episode_no", as_index=False)
        .agg(
            watch_users=("user_id", "nunique"),
            watch_exposures=("exposure_id", "nunique"),
            avg_completion=("completion_rate", "mean"),
            completed_episodes=("is_completed", "sum"),
        )
        .sort_values("episode_no")
    )
    episode_curve["previous_watch_users"] = episode_curve["watch_users"].shift(1)
    episode_curve["episode_retention_rate"] = episode_curve["watch_users"] / episode_curve["previous_watch_users"]
    episode_curve["episode_loss_rate"] = 1 - episode_curve["episode_retention_rate"]

    content_episode = watch.merge(content[["content_id", "genre", "content_format", "free_episode_count", "paywall_position"]], on="content_id", how="left")
    genre_episode_curve = (
        content_episode.groupby(["genre", "episode_no"], as_index=False)
        .agg(watch_users=("user_id", "nunique"), avg_completion=("completion_rate", "mean"))
    )

    free_paid_watch = (
        content_episode.groupby(["genre", "is_free"], as_index=False)
        .agg(
            watch_users=("user_id", "nunique"),
            watched_episodes=("watch_id", "count"),
            avg_completion=("completion_rate", "mean"),
            completed_episodes=("is_completed", "sum"),
        )
        .sort_values(["genre", "is_free"])
    )
    free_paid_watch["completion_count_rate"] = free_paid_watch["completed_episodes"] / free_paid_watch["watched_episodes"]

    paywall_base = content.merge(
        watch.groupby("content_id", as_index=False).agg(
            watch_users=("user_id", "nunique"),
            avg_completion=("completion_rate", "mean"),
            completed_episodes=("is_completed", "sum"),
        ),
        on="content_id",
        how="left",
    ).merge(
        orders.groupby("content_id", as_index=False).agg(paying_users=("user_id", "nunique"), gmv=("payment_amount", "sum")),
        on="content_id",
        how="left",
    )
    paywall_base = paywall_base.fillna({"watch_users": 0, "avg_completion": 0, "completed_episodes": 0, "paying_users": 0, "gmv": 0})
    paywall_base["pay_rate"] = paywall_base["paying_users"] / paywall_base["watch_users"].replace(0, np.nan)
    paywall_summary = paywall_base.groupby("free_episode_count", as_index=False).agg(
        contents=("content_id", "nunique"),
        watch_users=("watch_users", "sum"),
        paying_users=("paying_users", "sum"),
        gmv=("gmv", "sum"),
        avg_completion=("avg_completion", "mean"),
    )
    paywall_summary["pay_rate"] = paywall_summary["paying_users"] / paywall_summary["watch_users"].replace(0, np.nan)
    paywall_summary["gmv_per_content"] = paywall_summary["gmv"] / paywall_summary["contents"]

    episode_quality = episodes.merge(
        watch.groupby("episode_id", as_index=False).agg(
            watch_users=("user_id", "nunique"),
            avg_completion=("completion_rate", "mean"),
            completed=("is_completed", "sum"),
        ),
        on="episode_id",
        how="left",
    ).fillna({"watch_users": 0, "avg_completion": 0, "completed": 0})

    return {
        "episode_curve": episode_curve,
        "genre_episode_curve": genre_episode_curve,
        "free_paid_watch_summary": free_paid_watch,
        "paywall_free_episode_summary": paywall_summary,
        "episode_quality_summary": episode_quality,
    }


def content_matrix_and_quadrants(data: dict[str, pd.DataFrame], performance: pd.DataFrame) -> dict[str, pd.DataFrame]:
    exposure = data["exposure"]
    content = data["content"]
    positions = data["positions"]

    exp = exposure.merge(content[["content_id", "genre", "content_format", "production_level", "cover_style"]], on="content_id", how="left").merge(positions, on="position_id", how="left")
    genre_position_matrix = (
        exp.groupby(["genre", "position_name"], as_index=False)
        .agg(exposures=("exposure_id", "count"), clicks=("clicked", "sum"), uv=("user_id", "nunique"))
    )
    genre_position_matrix["ctr"] = genre_position_matrix["clicks"] / genre_position_matrix["exposures"]

    format_summary = performance.groupby("content_format", as_index=False).agg(
        contents=("content_id", "nunique"),
        exposures=("exposures", "sum"),
        clicks=("clicks", "sum"),
        play_exposures=("play_exposures", "sum"),
        follow_users=("follow_users", "sum"),
        paying_users=("paying_users", "sum"),
        gmv=("gmv", "sum"),
    )
    format_summary["ctr"] = format_summary["clicks"] / format_summary["exposures"]
    format_summary["pay_rate"] = format_summary["paying_users"] / format_summary["play_exposures"].replace(0, np.nan)

    production_summary = performance.groupby("production_level", as_index=False).agg(
        contents=("content_id", "nunique"),
        exposures=("exposures", "sum"),
        completion_rate=("completion_rate", "mean"),
        pay_rate=("pay_rate", "mean"),
        gmv=("gmv", "sum"),
    )

    cover_summary = performance.groupby("cover_style", as_index=False).agg(
        contents=("content_id", "nunique"),
        exposures=("exposures", "sum"),
        clicks=("clicks", "sum"),
        completion_rate=("completion_rate", "mean"),
        pay_rate=("pay_rate", "mean"),
        gmv=("gmv", "sum"),
    )
    cover_summary["ctr"] = cover_summary["clicks"] / cover_summary["exposures"]

    q = performance.copy()
    median_exposure = q["exposures"].median()
    median_pay = q["pay_rate"].median()
    q["traffic_quality_quadrant"] = np.select(
        [
            (q["exposures"] >= median_exposure) & (q["pay_rate"] >= median_pay),
            (q["exposures"] >= median_exposure) & (q["pay_rate"] < median_pay),
            (q["exposures"] < median_exposure) & (q["pay_rate"] >= median_pay),
            (q["exposures"] < median_exposure) & (q["pay_rate"] < median_pay),
        ],
        ["高流量高付费", "高流量低付费", "低流量高付费", "低流量低付费"],
        default="未分类",
    )
    quadrant_summary = q.groupby("traffic_quality_quadrant", as_index=False).agg(
        contents=("content_id", "nunique"),
        exposures=("exposures", "sum"),
        avg_completion=("completion_rate", "mean"),
        avg_pay_rate=("pay_rate", "mean"),
        gmv=("gmv", "sum"),
    )

    return {
        "genre_position_matrix": genre_position_matrix,
        "content_format_summary": format_summary.sort_values("gmv", ascending=False),
        "production_level_summary": production_summary.sort_values("gmv", ascending=False),
        "cover_style_summary": cover_summary.sort_values("gmv", ascending=False),
        "content_quadrant": q.sort_values("gmv", ascending=False),
        "content_quadrant_summary": quadrant_summary.sort_values("gmv", ascending=False),
    }


def payment_and_strategy_analysis(data: dict[str, pd.DataFrame], performance: pd.DataFrame) -> dict[str, pd.DataFrame]:
    orders = data["orders"]
    follows = data["follows"]
    watch = data["watch"]
    users = data["users"]
    content = data["content"]

    order_detail = orders.merge(users[["user_id", "user_segment", "city_tier", "device_type", "is_new_user"]], on="user_id", how="left").merge(
        content[["content_id", "genre", "content_format", "free_episode_count", "production_level"]],
        on="content_id",
        how="left",
    )
    discount_summary = order_detail.groupby("discount_type", as_index=False).agg(
        orders=("order_id", "nunique"),
        paying_users=("user_id", "nunique"),
        gmv=("payment_amount", "sum"),
        avg_order_amount=("payment_amount", "mean"),
        avg_unlock_episodes=("unlock_episode_count", "mean"),
    )
    discount_summary["gmv_share"] = discount_summary["gmv"] / discount_summary["gmv"].sum()

    user_payment_path = (
        orders.groupby(["user_id", "content_id"], as_index=False)
        .agg(first_order_time=("order_time", "min"), orders=("order_id", "nunique"), gmv=("payment_amount", "sum"))
        .merge(
            follows.groupby(["user_id", "content_id"], as_index=False).agg(first_follow_time=("follow_time", "min")),
            on=["user_id", "content_id"],
            how="left",
        )
    )
    user_payment_path["paid_after_follow"] = user_payment_path["first_follow_time"].notna() & (user_payment_path["first_order_time"] >= user_payment_path["first_follow_time"])
    payment_path_summary = user_payment_path.groupby("paid_after_follow", as_index=False).agg(
        user_content_pairs=("user_id", "count"),
        avg_orders=("orders", "mean"),
        gmv=("gmv", "sum"),
    )
    payment_path_summary["gmv_share"] = payment_path_summary["gmv"] / payment_path_summary["gmv"].sum()

    follow_pairs = follows[["user_id", "content_id"]].drop_duplicates()
    paid_pairs = orders[["user_id", "content_id"]].drop_duplicates()
    follow_unpaid = follow_pairs.merge(paid_pairs.assign(is_paid=1), on=["user_id", "content_id"], how="left")
    follow_unpaid_count = int(follow_unpaid["is_paid"].isna().sum())
    avg_order_amount = orders["payment_amount"].mean()
    scenarios = pd.DataFrame(
        {
            "scenario": ["保守", "中性", "积极"],
            "reachable_rate": [0.35, 0.45, 0.55],
            "coupon_conversion_rate": [0.06, 0.10, 0.14],
            "discount_cost_per_order": [0.35, 0.45, 0.55],
        }
    )
    scenarios["follow_unpaid_pairs"] = follow_unpaid_count
    scenarios["estimated_incremental_orders"] = (scenarios["follow_unpaid_pairs"] * scenarios["reachable_rate"] * scenarios["coupon_conversion_rate"]).round().astype(int)
    scenarios["estimated_incremental_gmv"] = scenarios["estimated_incremental_orders"] * avg_order_amount
    scenarios["estimated_coupon_cost"] = scenarios["estimated_incremental_orders"] * scenarios["discount_cost_per_order"]
    scenarios["estimated_net_revenue"] = scenarios["estimated_incremental_gmv"] - scenarios["estimated_coupon_cost"]

    content_strategy = performance.copy()
    content_strategy["recommended_action"] = np.select(
        [
            (content_strategy["exposures"] >= content_strategy["exposures"].quantile(0.70)) & (content_strategy["completion_rate"] < content_strategy["completion_rate"].quantile(0.40)),
            (content_strategy["completion_rate"] >= content_strategy["completion_rate"].quantile(0.70)) & (content_strategy["exposures"] < content_strategy["exposures"].quantile(0.40)),
            (content_strategy["follow_rate"] >= content_strategy["follow_rate"].quantile(0.70)) & (content_strategy["pay_rate"] < content_strategy["pay_rate"].quantile(0.40)),
            (content_strategy["pay_rate"] >= content_strategy["pay_rate"].quantile(0.70)) & (content_strategy["exposures"] >= content_strategy["exposures"].quantile(0.50)),
        ],
        ["封面标题复盘", "推荐流量加权", "付费卡点测试", "稳定放量"],
        default="持续观察",
    )
    strategy_summary = content_strategy.groupby("recommended_action", as_index=False).agg(
        contents=("content_id", "nunique"),
        exposures=("exposures", "sum"),
        watch_users=("watch_users", "sum"),
        paying_users=("paying_users", "sum"),
        gmv=("gmv", "sum"),
    )

    user_first_watch = watch.groupby(["user_id", "content_id"], as_index=False).agg(first_watch_time=("start_time", "min"))
    time_to_pay = orders.groupby(["user_id", "content_id"], as_index=False).agg(first_order_time=("order_time", "min")).merge(
        user_first_watch,
        on=["user_id", "content_id"],
        how="left",
    )
    time_to_pay["minutes_to_pay"] = (time_to_pay["first_order_time"] - time_to_pay["first_watch_time"]).dt.total_seconds() / 60
    time_to_pay = time_to_pay[time_to_pay["minutes_to_pay"].between(0, 60 * 24 * 30)]
    time_to_pay["pay_time_bucket"] = pd.cut(
        time_to_pay["minutes_to_pay"],
        bins=[0, 5, 30, 120, 720, 1440, 60 * 24 * 30],
        labels=["5分钟内", "5-30分钟", "30-120分钟", "2-12小时", "12-24小时", "1天以上"],
        include_lowest=True,
    )
    pay_time_summary = time_to_pay.groupby("pay_time_bucket", observed=False, as_index=False).agg(paid_pairs=("user_id", "count"))
    pay_time_summary["share"] = pay_time_summary["paid_pairs"] / pay_time_summary["paid_pairs"].sum()

    return {
        "order_detail": order_detail,
        "discount_summary": discount_summary.sort_values("gmv", ascending=False),
        "payment_path_summary": payment_path_summary,
        "strategy_scenario_simulation": scenarios,
        "content_strategy_actions": content_strategy.sort_values("gmv", ascending=False),
        "content_strategy_summary": strategy_summary.sort_values("gmv", ascending=False),
        "pay_time_summary": pay_time_summary,
    }


def data_quality(raw_exposure: pd.DataFrame, clean_exposure: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "issue_type": ["重复 exposure_id", "position_id 缺失", "异常日期", "清洗后有效率"],
            "value": [
                raw_exposure["exposure_id"].duplicated().sum(),
                raw_exposure["position_id"].isna().sum(),
                (~raw_exposure["exposure_time"].between("2026-04-01", "2026-04-30 23:59:59")).sum(),
                len(clean_exposure) / len(raw_exposure),
            ],
        }
    )


def save_outputs(tables: dict[str, pd.DataFrame]) -> None:
    for name, df in tables.items():
        df.to_csv(TABLE_DIR / f"{name}.csv", index=False, encoding="utf-8-sig")


def save_charts(tables: dict[str, pd.DataFrame]) -> None:
    font_manager = importlib.import_module("matplotlib.font_manager")
    font_path = Path("C:/Windows/Fonts/msyh.ttc")
    if font_path.exists():
        font_manager.fontManager.addfont(str(font_path))
    plt.rcParams["font.family"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    funnel = tables["funnel_summary"]
    fig, ax = plt.subplots(figsize=(9, 4.8))
    ax.bar(funnel["step_name"], funnel["events_or_pairs"], color=["#31572C", "#4F772D", "#90A955", "#ECF39E", "#F4A261", "#E76F51"])
    ax.set_title("曝光-点击-播放-完播-追更-付费转化漏斗")
    ax.set_ylabel("事件/用户内容对数量")
    for i, value in enumerate(funnel["events_or_pairs"]):
        ax.text(i, value, f"{value:,.0f}", ha="center", va="bottom", fontsize=9)
    fig.tight_layout()
    fig.savefig(CHART_DIR / "01_conversion_funnel.png", dpi=160)
    plt.close(fig)

    daily = tables["daily_metrics"]
    fig, axes = plt.subplots(3, 1, figsize=(12, 9), sharex=True)
    axes[0].plot(daily["event_date"], daily["exposures"], color="#4C78A8", marker="o")
    axes[0].set_title("每日曝光量")
    axes[1].plot(daily["event_date"], daily["ctr"], color="#F58518", marker="o")
    axes[1].set_title("每日 CTR")
    axes[1].yaxis.set_major_formatter(lambda x, pos: f"{x:.0%}")
    axes[2].plot(daily["event_date"], daily["gmv"], color="#54A24B", marker="o")
    axes[2].set_title("每日 GMV")
    axes[2].tick_params(axis="x", rotation=45)
    fig.tight_layout()
    fig.savefig(CHART_DIR / "02_daily_trend.png", dpi=160)
    plt.close(fig)

    top = tables["content_performance"].head(15).sort_values("gmv")
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.barh(top["content_title"], top["gmv"], color="#4C78A8")
    ax.set_title("剧集 GMV Top15")
    ax.set_xlabel("GMV")
    fig.tight_layout()
    fig.savefig(CHART_DIR / "03_content_gmv_top15.png", dpi=160)
    plt.close(fig)

    genre = tables["genre_summary"].sort_values("gmv", ascending=True)
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    axes[0].barh(genre["genre"], genre["gmv"], color="#54A24B")
    axes[0].set_title("题材 GMV")
    axes[1].barh(genre["genre"], genre["pay_rate"], color="#E45756")
    axes[1].set_title("题材付费率")
    axes[1].xaxis.set_major_formatter(lambda x, pos: f"{x:.0%}")
    fig.tight_layout()
    fig.savefig(CHART_DIR / "04_genre_performance.png", dpi=160)
    plt.close(fig)

    pos = tables["position_summary"].sort_values("exposures", ascending=True)
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    axes[0].barh(pos["position_name"], pos["exposures"], color="#4C78A8")
    axes[0].set_title("推荐位曝光量")
    axes[1].barh(pos["position_name"], pos["pay_rate"], color="#F58518")
    axes[1].set_title("推荐位付费率")
    axes[1].xaxis.set_major_formatter(lambda x, pos: f"{x:.0%}")
    fig.tight_layout()
    fig.savefig(CHART_DIR / "05_position_performance.png", dpi=160)
    plt.close(fig)

    segment = tables["user_segment_summary"].sort_values("arpu", ascending=True)
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.barh(segment["user_segment"], segment["arpu"], color="#72B7B2")
    ax.set_title("用户分层 ARPU")
    ax.set_xlabel("ARPU")
    fig.tight_layout()
    fig.savefig(CHART_DIR / "06_user_segment_arpu.png", dpi=160)
    plt.close(fig)

    quality = tables["data_quality_issues"].copy()
    quality_plot = quality[quality["issue_type"] != "清洗后有效率"]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.bar(quality_plot["issue_type"], quality_plot["value"], color="#B279A2")
    ax.set_title("原始曝光日志数据质量问题")
    ax.set_ylabel("记录数")
    for i, value in enumerate(quality_plot["value"]):
        ax.text(i, value, f"{value:,.0f}", ha="center", va="bottom", fontsize=9)
    fig.tight_layout()
    fig.savefig(CHART_DIR / "07_data_quality_issues.png", dpi=160)
    plt.close(fig)

    profile = tables["user_profile_by_age_group"].copy()
    profile["age_group"] = profile["age_group"].fillna("未知").astype(str)
    profile = profile.sort_values("age_group")
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    axes[0].bar(profile["age_group"], profile["active_users"], color="#4C78A8")
    axes[0].set_title("年龄段活跃用户数")
    axes[0].tick_params(axis="x", rotation=30)
    axes[1].bar(profile["age_group"], profile["pay_rate"], color="#E45756")
    axes[1].set_title("年龄段付费率")
    axes[1].yaxis.set_major_formatter(lambda x, pos: f"{x:.0%}")
    axes[1].tick_params(axis="x", rotation=30)
    fig.tight_layout()
    fig.savefig(CHART_DIR / "08_age_profile.png", dpi=160)
    plt.close(fig)

    device = tables["user_profile_by_device_type"].sort_values("arpu", ascending=True)
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.barh(device["device_type"], device["arpu"], color="#72B7B2")
    ax.set_title("不同设备 ARPU")
    ax.set_xlabel("ARPU")
    fig.tight_layout()
    fig.savefig(CHART_DIR / "09_device_arpu.png", dpi=160)
    plt.close(fig)

    episode_curve = tables["episode_curve"].head(30)
    fig, axes = plt.subplots(2, 1, figsize=(12, 8), sharex=True)
    axes[0].plot(episode_curve["episode_no"], episode_curve["watch_users"], marker="o", color="#4C78A8")
    axes[0].set_title("前30集观看用户衰减")
    axes[0].set_ylabel("观看用户数")
    axes[1].plot(episode_curve["episode_no"], episode_curve["avg_completion"], marker="o", color="#F58518")
    axes[1].set_title("前30集平均完成度")
    axes[1].set_xlabel("集数")
    axes[1].yaxis.set_major_formatter(lambda x, pos: f"{x:.0%}")
    fig.tight_layout()
    fig.savefig(CHART_DIR / "10_episode_decay_curve.png", dpi=160)
    plt.close(fig)

    free_paid = tables["free_paid_watch_summary"].copy()
    pivot = free_paid.pivot(index="genre", columns="is_free", values="avg_completion").fillna(0)
    pivot.columns = ["付费集" if col is False else "免费集" for col in pivot.columns]
    pivot = pivot.sort_values(pivot.columns[0], ascending=True)
    fig, ax = plt.subplots(figsize=(10, 5.5))
    pivot.plot(kind="barh", ax=ax, color=["#4C78A8", "#F58518"])
    ax.set_title("免费集与付费集平均完成度")
    ax.xaxis.set_major_formatter(lambda x, pos: f"{x:.0%}")
    fig.tight_layout()
    fig.savefig(CHART_DIR / "11_free_paid_completion.png", dpi=160)
    plt.close(fig)

    paywall = tables["paywall_free_episode_summary"].sort_values("free_episode_count")
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    axes[0].plot(paywall["free_episode_count"], paywall["pay_rate"], marker="o", color="#E45756")
    axes[0].set_title("免费集数与付费率")
    axes[0].set_xlabel("免费集数")
    axes[0].yaxis.set_major_formatter(lambda x, pos: f"{x:.0%}")
    axes[1].bar(paywall["free_episode_count"].astype(str), paywall["gmv_per_content"], color="#54A24B")
    axes[1].set_title("免费集数与单剧 GMV")
    axes[1].set_xlabel("免费集数")
    fig.tight_layout()
    fig.savefig(CHART_DIR / "12_paywall_free_episode.png", dpi=160)
    plt.close(fig)

    matrix = tables["genre_position_matrix"].pivot(index="genre", columns="position_name", values="ctr").fillna(0)
    fig, ax = plt.subplots(figsize=(11, 6))
    im = ax.imshow(matrix.to_numpy(), aspect="auto", cmap="YlGnBu")
    ax.set_title("题材 x 推荐位 CTR 热力图")
    ax.set_xticks(np.arange(len(matrix.columns)))
    ax.set_xticklabels(matrix.columns, rotation=35, ha="right")
    ax.set_yticks(np.arange(len(matrix.index)))
    ax.set_yticklabels(matrix.index)
    for i in range(matrix.shape[0]):
        for j in range(matrix.shape[1]):
            ax.text(j, i, f"{matrix.iloc[i, j]:.0%}", ha="center", va="center", fontsize=8)
    fig.colorbar(im, ax=ax, format=lambda x, pos: f"{x:.0%}")
    fig.tight_layout()
    fig.savefig(CHART_DIR / "13_genre_position_ctr_heatmap.png", dpi=160)
    plt.close(fig)

    quadrant = tables["content_quadrant"]
    fig, ax = plt.subplots(figsize=(9, 6))
    colors = {"高流量高付费": "#54A24B", "高流量低付费": "#E45756", "低流量高付费": "#F58518", "低流量低付费": "#9D9DA1"}
    for label, part in quadrant.groupby("traffic_quality_quadrant"):
        ax.scatter(part["exposures"], part["pay_rate"], s=np.sqrt(part["gmv"] + 1) * 10, alpha=0.65, label=label, color=colors.get(label, "#4C78A8"))
    ax.set_title("内容流量质量四象限")
    ax.set_xlabel("曝光量")
    ax.set_ylabel("付费率")
    ax.yaxis.set_major_formatter(lambda x, pos: f"{x:.0%}")
    ax.legend()
    fig.tight_layout()
    fig.savefig(CHART_DIR / "14_content_quadrant.png", dpi=160)
    plt.close(fig)

    cover = tables["cover_style_summary"].sort_values("ctr", ascending=True)
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    axes[0].barh(cover["cover_style"], cover["ctr"], color="#4C78A8")
    axes[0].set_title("封面标题风格 CTR")
    axes[0].xaxis.set_major_formatter(lambda x, pos: f"{x:.0%}")
    axes[1].barh(cover["cover_style"], cover["completion_rate"], color="#F58518")
    axes[1].set_title("封面标题风格完播表现")
    axes[1].xaxis.set_major_formatter(lambda x, pos: f"{x:.0%}")
    fig.tight_layout()
    fig.savefig(CHART_DIR / "15_cover_style_performance.png", dpi=160)
    plt.close(fig)

    discount = tables["discount_summary"].sort_values("gmv", ascending=True)
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.barh(discount["discount_type"], discount["gmv"], color="#54A24B")
    ax.set_title("优惠类型 GMV 贡献")
    ax.set_xlabel("GMV")
    fig.tight_layout()
    fig.savefig(CHART_DIR / "16_discount_gmv.png", dpi=160)
    plt.close(fig)

    pay_time = tables["pay_time_summary"].copy()
    pay_time["pay_time_bucket"] = pay_time["pay_time_bucket"].astype(str)
    fig, axes = plt.subplots(1, 2, figsize=(14, 4.8), gridspec_kw={"width_ratios": [1.45, 1]})
    axes[0].bar(pay_time["pay_time_bucket"], pay_time["share"], color="#F58518")
    axes[0].set_title("首次观看到付费时间分布")
    axes[0].set_ylabel("占比")
    axes[0].yaxis.set_major_formatter(lambda x, pos: f"{x:.0%}")
    axes[0].tick_params(axis="x", rotation=25)
    axes[0].set_ylim(0, 1.08)
    for idx, row in pay_time.iterrows():
        label = f"{int(row['paid_pairs']):,}\n{row['share']:.2%}"
        axes[0].text(idx, min(row["share"] + 0.025, 1.03), label, ha="center", va="bottom", fontsize=9)

    detail = pay_time[pay_time["pay_time_bucket"] != "5-30分钟"].copy()
    axes[1].bar(detail["pay_time_bucket"], detail["share"], color="#72B7B2")
    axes[1].set_title("非主区间放大")
    axes[1].set_ylabel("占比")
    axes[1].yaxis.set_major_formatter(lambda x, pos: f"{x:.1%}")
    axes[1].tick_params(axis="x", rotation=25)
    detail_max = float(detail["share"].max()) if len(detail) else 0
    axes[1].set_ylim(0, max(0.01, detail_max * 1.35))
    for idx, row in enumerate(detail.itertuples(index=False)):
        axes[1].text(idx, row.share + max(0.0002, detail_max * 0.04), f"{int(row.paid_pairs):,}\n{row.share:.2%}", ha="center", va="bottom", fontsize=9)
    fig.tight_layout()
    fig.savefig(CHART_DIR / "17_time_to_pay_distribution.png", dpi=160)
    plt.close(fig)

    scenario = tables["strategy_scenario_simulation"]
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    axes[0].bar(scenario["scenario"], scenario["estimated_incremental_orders"], color="#4C78A8")
    axes[0].set_title("追更未付费召回预计增量订单")
    axes[1].bar(scenario["scenario"], scenario["estimated_net_revenue"], color="#54A24B")
    axes[1].set_title("追更未付费召回预计净收入")
    fig.tight_layout()
    fig.savefig(CHART_DIR / "18_strategy_simulation.png", dpi=160)
    plt.close(fig)

    action = tables["content_strategy_summary"].sort_values("gmv", ascending=True)
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.barh(action["recommended_action"], action["contents"], color="#B279A2")
    ax.set_title("内容运营动作分布")
    ax.set_xlabel("内容数")
    fig.tight_layout()
    fig.savefig(CHART_DIR / "19_content_action_distribution.png", dpi=160)
    plt.close(fig)


def write_docs(tables: dict[str, pd.DataFrame], data: dict[str, pd.DataFrame]) -> None:
    metrics = tables["core_metrics"].set_index("metric")["value"]
    funnel = tables["funnel_summary"]
    problem_counts = tables["content_problem_tags"]["problem_type"].value_counts()
    strongest_genre = tables["genre_summary"].iloc[0]
    weakest_position = tables["position_summary"].sort_values("pay_rate").iloc[0]

    final_metrics = f"""# 核心指标结果

| 指标 | 结果 |
| --- | ---: |
| 原始曝光日志 | {int(data["summary"].loc["raw_exposure_rows"]):,} 条 |
| 清洗后曝光日志 | {int(data["summary"].loc["clean_exposure_rows"]):,} 条 |
| 用户数 | {int(data["summary"].loc["users"]):,} |
| 短剧数 | {int(data["summary"].loc["contents"]):,} |
| 观看日志 | {int(data["summary"].loc["watch_rows"]):,} 条 |
| 付费订单 | {int(data["summary"].loc["orders"]):,} 笔 |
| CTR | {metrics["CTR"]:.2%} |
| 播放转化率 | {metrics["播放转化率"]:.2%} |
| 完播率 | {metrics["完播率"]:.2%} |
| 追更率 | {metrics["追更率"]:.2%} |
| 付费率 | {metrics["付费率"]:.2%} |
| GMV | {metrics["GMV"]:,.2f} |
| ARPU | {metrics["ARPU"]:.2f} |
| ARPPU | {metrics["ARPPU"]:.2f} |

## 主要结论

1. 漏斗中点击后播放转化率为 {funnel.loc[funnel["step_name"] == "播放", "step_conversion_rate"].iloc[0]:.2%}，需要重点检查落地页加载、首集开头吸引力和推荐匹配。
2. 追更后付费转化率为 {funnel.loc[funnel["step_name"] == "付费", "step_conversion_rate"].iloc[0]:.2%}，适合通过免费集数、限免券和付费卡点做 A/B 测试。
3. GMV 最高题材为 {strongest_genre["genre"]}，可作为后续内容采买和推荐放量的优先方向。
4. 付费率最低推荐位为 {weakest_position["position_name"]}，需要复盘流量质量和内容承接。
5. 已识别内容问题：{problem_counts.to_dict()}。
"""
    (DOC_DIR / "final_metrics.md").write_text(final_metrics, encoding="utf-8")

    resume = f"""# 简历项目描述

**短剧内容平台用户观看与付费转化分析**  
个人项目 / 数据分析

- 基于 Python 构建模拟短剧平台 30 天用户曝光、点击、观看、追更与付费解锁数据，设计用户、内容、剧集、推荐位、观看日志、付费订单等数据表，清洗后保留曝光日志 {int(data["summary"].loc["clean_exposure_rows"]) / 10000:.1f} 万条、观看日志 {int(data["summary"].loc["watch_rows"]) / 10000:.1f} 万条
- 使用 SQL 与 Python 搭建“曝光-点击-播放-完播-追更-付费”转化漏斗，计算 CTR、播放转化率、完播率、追更率、付费率、ARPU、ARPPU 等指标，定位点击后播放和追更后付费为重点流失环节
- 从题材、内容形态、上线周期、推荐位和用户分层维度拆解短剧表现，识别高曝光低完播、高完播低曝光、高追更低付费内容，并输出推荐流量分配、封面标题优化、免费集数调整和限免活动策略
- 输出 Power BI 看板所需明细表和汇总表，覆盖核心指标趋势、剧集排行榜、题材表现、转化漏斗和付费用户画像，支持内容运营监控与活动复盘
"""
    (DOC_DIR / "resume_bullets.md").write_text(resume, encoding="utf-8")


def main() -> None:
    ensure_dirs()
    data = load_data()
    funnel = build_funnel(data)
    performance = content_performance(data)
    tables = {
        "data_quality_issues": data_quality(data["raw_exposure"], data["exposure"]),
        "funnel_summary": funnel,
        "core_metrics": build_core_metrics(data, funnel),
        "daily_metrics": build_daily_metrics(data),
        "content_performance": performance,
        "content_problem_tags": content_problem_tags(performance),
    }
    tables.update(dimension_breakdowns(data, performance))
    tables.update(user_profile_tables(data))
    tables.update(watch_depth_analysis(data))
    tables.update(content_matrix_and_quadrants(data, performance))
    tables.update(payment_and_strategy_analysis(data, performance))
    save_outputs(tables)
    save_charts(tables)
    write_docs(tables, data)
    print(tables["core_metrics"].to_string(index=False))


if __name__ == "__main__":
    main()
