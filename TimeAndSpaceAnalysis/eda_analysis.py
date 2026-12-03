"""Descriptive seasonal and regional analysis for the integrated dataset."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
FEATURES = ["pm25", "temperature", "humidity", "rainfall", "wind_speed"]
WEATHER_FEATURES = ["temperature", "humidity", "rainfall", "wind_speed"]
SEASON_ORDER = ["Spring", "Summer", "Autumn", "Winter"]
REGION_ORDER = ["North", "West", "South", "East"]
FEATURE_LABELS = {
    "pm25": "PM2.5 (μg/m³)",
    "temperature": "氣溫 (°C)",
    "humidity": "相對濕度 (%)",
    "rainfall": "降雨量 (mm)",
    "wind_speed": "風速 (m/s)",
}
GROUP_LABELS = {
    "Spring": "春季",
    "Summer": "夏季",
    "Autumn": "秋季",
    "Winter": "冬季",
    "North": "北部（新北市）",
    "West": "中部（臺中市）",
    "South": "南部（屏東縣）",
    "East": "東部（花蓮縣）",
}
COLORS = ["#4C78A8", "#F58518", "#54A24B", "#E45756"]


def validate_dataset(df):
    required = {
        "date", "season", "aq_station_id", "aq_station_name",
        "geographic_region", *FEATURES,
    }
    missing = sorted(required.difference(df.columns))
    if missing:
        raise ValueError(f"Dataset is missing required columns: {', '.join(missing)}")
    if df.empty:
        raise ValueError("Dataset contains no observations")

    unexpected_seasons = set(df["season"].dropna()).difference(SEASON_ORDER)
    unexpected_regions = set(df["geographic_region"].dropna()).difference(REGION_ORDER)
    if unexpected_seasons or unexpected_regions:
        raise ValueError(
            "Unexpected group values: "
            f"seasons={sorted(unexpected_seasons)}, regions={sorted(unexpected_regions)}"
        )


def summarize_station_means(df):
    """Return one observation per AQ station and season, and per station overall."""
    seasonal = (
        df.groupby(
            ["season", "aq_station_id", "aq_station_name", "geographic_region"],
            observed=True,
            as_index=False,
        )[FEATURES]
        .mean()
    )
    annual = (
        df.groupby(
            ["geographic_region", "aq_station_id", "aq_station_name"],
            observed=True,
            as_index=False,
        )[FEATURES]
        .mean()
    )
    return seasonal, annual


def summarize_daily_groups(df):
    records = []
    for group_column, group_order in (
        ("season", SEASON_ORDER),
        ("geographic_region", REGION_ORDER),
    ):
        for group in group_order:
            subset = df.loc[df[group_column].eq(group)]
            if subset.empty:
                continue
            for feature in FEATURES:
                values = subset[feature].dropna()
                records.append({
                    "group_type": group_column,
                    "group": group,
                    "group_label": GROUP_LABELS[group],
                    "feature": feature,
                    "valid_station_days": len(values),
                    "station_count": subset["aq_station_id"].nunique(),
                    "daily_mean": values.mean(),
                    "daily_median": values.median(),
                    "daily_std": values.std(),
                })
    return pd.DataFrame.from_records(records)


def calculate_spearman(df):
    complete = df[FEATURES].dropna()
    if len(complete) < 2:
        raise ValueError("At least two complete observations are required for correlation")
    return complete.corr(method="spearman"), len(complete)


def _configure_plot_style():
    plt.rcParams["font.sans-serif"] = [
        "Microsoft JhengHei",
        "Microsoft YaHei",
        "SimHei",
        "DejaVu Sans",
    ]
    plt.rcParams["axes.unicode_minus"] = False


def _draw_group_boxplots(axes, summary, group_column, groups, features, title):
    station_counts = summary.groupby(group_column, observed=True)["aq_station_id"].nunique()
    labels = [
        f"{GROUP_LABELS[group]}\n(n={station_counts.get(group, 0)} 站)"
        for group in groups
    ]

    for axis, feature in zip(np.asarray(axes).reshape(-1), features):
        samples = [
            summary.loc[summary[group_column].eq(group), feature].dropna().to_numpy()
            for group in groups
        ]
        positions = np.arange(1, len(groups) + 1)
        boxes = axis.boxplot(
            samples,
            positions=positions,
            widths=0.55,
            patch_artist=True,
            showfliers=False,
        )
        for box, color in zip(boxes["boxes"], COLORS):
            box.set_facecolor(color)
            box.set_alpha(0.35)
        for position, values, color in zip(positions, samples, COLORS):
            if len(values):
                offsets = np.linspace(-0.09, 0.09, len(values))
                axis.scatter(
                    position + offsets,
                    values,
                    color=color,
                    edgecolor="white",
                    linewidth=0.5,
                    s=36,
                    zorder=3,
                )
                axis.scatter(
                    position,
                    np.mean(values),
                    marker="D",
                    color="#222222",
                    s=28,
                    zorder=4,
                )
        axis.set_xticks(positions, labels)
        axis.set_ylabel(FEATURE_LABELS[feature])
        axis.set_title(FEATURE_LABELS[feature], fontsize=11)
        axis.grid(axis="y", alpha=0.25)
    return title


def plot_group_comparison(summary, group_column, groups, features, title, output_path):
    _configure_plot_style()
    if len(features) == 1:
        figure, axis = plt.subplots(figsize=(9, 5.5))
        axes = [axis]
    else:
        figure, axes = plt.subplots(2, 2, figsize=(13, 9))
    _draw_group_boxplots(axes, summary, group_column, groups, features, title)
    figure.suptitle(
        f"{title}\n每個點代表一個空品站的分組平均；菱形為站點平均",
        fontsize=14,
    )
    figure.tight_layout(rect=(0, 0, 1, 0.91))
    figure.savefig(output_path, dpi=160, bbox_inches="tight")
    plt.close(figure)


def plot_spearman_heatmap(correlation, complete_count, output_path):
    _configure_plot_style()
    labels = [FEATURE_LABELS[feature] for feature in FEATURES]
    figure, axis = plt.subplots(figsize=(8, 6.5))
    image = axis.imshow(correlation.loc[FEATURES, FEATURES], cmap="RdBu_r", vmin=-1, vmax=1)
    axis.set_xticks(np.arange(len(FEATURES)), labels, rotation=35, ha="right")
    axis.set_yticks(np.arange(len(FEATURES)), labels)
    for row in range(len(FEATURES)):
        for column in range(len(FEATURES)):
            axis.text(
                column,
                row,
                f"{correlation.iloc[row, column]:.2f}",
                ha="center",
                va="center",
                color="white" if abs(correlation.iloc[row, column]) > 0.55 else "#222222",
            )
    figure.colorbar(image, ax=axis, label="Spearman 相關係數 (-1 至 +1)")
    axis.set_title(
        f"氣象特徵與 PM2.5 的 Spearman 相關\n"
        f"完整觀測 n={complete_count:,}；相關不代表因果",
        pad=14,
    )
    figure.tight_layout()
    figure.savefig(output_path, dpi=160, bbox_inches="tight")
    plt.close(figure)


def run(
    input_path=ROOT / "data" / "processed" / "integrated_dataset.csv",
    output_root=ROOT / "TimeAndSpaceAnalysis",
):
    input_path = Path(input_path)
    output_root = Path(output_root)
    figures_dir = output_root / "figures"
    tables_dir = output_root / "tables"
    figures_dir.mkdir(parents=True, exist_ok=True)
    tables_dir.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(
        input_path,
        encoding="utf-8-sig",
        parse_dates=["date"],
        dtype={"aq_station_id": "string", "weather_station_id": "string"},
    )
    validate_dataset(df)
    seasonal, annual = summarize_station_means(df)
    daily_summary = summarize_daily_groups(df)
    correlation, complete_count = calculate_spearman(df)

    daily_summary.to_csv(tables_dir / "group_daily_summary.csv", index=False, encoding="utf-8-sig")
    seasonal.to_csv(tables_dir / "station_season_means.csv", index=False, encoding="utf-8-sig")
    annual.to_csv(tables_dir / "station_annual_means.csv", index=False, encoding="utf-8-sig")
    correlation.to_csv(tables_dir / "spearman_correlations.csv", encoding="utf-8-sig")

    plot_group_comparison(
        seasonal, "season", SEASON_ORDER, ["pm25"],
        "不同季節的 PM2.5 差異", figures_dir / "season_air_quality.png",
    )
    plot_group_comparison(
        seasonal, "season", SEASON_ORDER, WEATHER_FEATURES,
        "不同季節的天氣差異", figures_dir / "season_weather.png",
    )
    plot_group_comparison(
        annual, "geographic_region", REGION_ORDER, ["pm25"],
        "不同地區的 PM2.5 差異", figures_dir / "region_air_quality.png",
    )
    plot_group_comparison(
        annual, "geographic_region", REGION_ORDER, WEATHER_FEATURES,
        "不同地區的天氣差異", figures_dir / "region_weather.png",
    )
    plot_spearman_heatmap(
        correlation, complete_count, figures_dir / "weather_pm25_spearman.png",
    )
    print(f"[EDA] {len(df)} station-days; {df['aq_station_id'].nunique()} AQ stations")
    print(f"[EDA] Figures: {figures_dir}")
    print(f"[EDA] Tables: {tables_dir}")
    return figures_dir, tables_dir
