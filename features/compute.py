"""파생 피처 및 유니버스 불리언 계산."""

from __future__ import annotations

import numpy as np
import pandas as pd

from etl.config import (
    MCAP_TOP_PCT,
    MIN_LISTING_DAYS,
    MIN_PRICE,
    MIN_TRADING_VALUE,
)


def _rolling_z(series: pd.Series, window: int) -> pd.Series:
    mean = series.rolling(window, min_periods=window).mean()
    std = series.rolling(window, min_periods=window).std(ddof=0)
    return (series - mean) / std.replace(0, np.nan)


def compute_features(panel: pd.DataFrame) -> pd.DataFrame:
    """패널에 파생 피처·유니버스 컬럼 추가."""
    df = panel.sort_values(["symbol", "date"]).copy()

    df["turnover"] = df["trading_value"] / df["market_cap"].replace(0, np.nan)

    df["vol_ma5"] = df.groupby("symbol", observed=True)["volume"].transform(
        lambda s: s.rolling(5, min_periods=5).mean()
    )
    df["vol_ma60"] = df.groupby("symbol", observed=True)["volume"].transform(
        lambda s: s.rolling(60, min_periods=60).mean()
    )
    df["dryup"] = df["vol_ma5"] / df["vol_ma60"].replace(0, np.nan)

    hl_range = df["high"] - df["low"]
    df["clv"] = np.where(hl_range > 0, (df["close"] - df["low"]) / hl_range, np.nan)

    for win, col in [(5, "ma5"), (20, "ma20"), (60, "ma60")]:
        df[col] = df.groupby("symbol", observed=True)["close"].transform(
            lambda s, w=win: s.rolling(w, min_periods=w).mean()
        )

    ma_max = df[["ma5", "ma20", "ma60"]].max(axis=1)
    ma_min = df[["ma5", "ma20", "ma60"]].min(axis=1)
    df["ma_spread"] = (ma_max - ma_min) / df["close"].replace(0, np.nan)

    df["high_60d"] = df.groupby("symbol", observed=True)["high"].transform(
        lambda s: s.rolling(60, min_periods=60).max()
    )
    df["pct_from_60d_high"] = df["close"] / df["high_60d"].replace(0, np.nan) - 1

    df["turnover_z60"] = df.groupby("symbol", observed=True)["turnover"].transform(
        lambda s: _rolling_z(s, 60)
    )

    df["value_ma20"] = df.groupby("symbol", observed=True)["trading_value"].transform(
        lambda s: s.rolling(20, min_periods=20).mean()
    )
    df["listing_days"] = df.groupby("symbol", observed=True).cumcount() + 1

    # T-1 종가 기준 유니버스 (§4.1)
    lag_cols = df.groupby("symbol", observed=True)[
        ["close", "market_cap", "value_ma20", "listing_days"]
    ].shift(1)
    lag_cols.columns = [f"{c}_lag1" for c in lag_cols.columns]
    df = pd.concat([df, lag_cols], axis=1)

    df["mcap_pct_rank"] = df.groupby("date")["market_cap_lag1"].rank(
        pct=True, ascending=True
    )

    df["in_universe"] = (
        (df["mcap_pct_rank"] >= (1 - MCAP_TOP_PCT))
        & (df["value_ma20_lag1"] >= MIN_TRADING_VALUE)
        & (df["close_lag1"] >= MIN_PRICE)
        & (df["listing_days_lag1"] >= MIN_LISTING_DAYS)
    )

    df = df.sort_values(["date", "symbol"]).reset_index(drop=True)
    return df
