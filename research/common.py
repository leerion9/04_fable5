"""Phase 2 공통: 패널 로드, 전방 수익률, 이벤트 필터."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from etl.config import INSAMPLE_END, PANEL_FEATURES_PATH, REPORTS_DIR

PHASE2_REPORT_DIR = REPORTS_DIR / "phase2"
PHASE2B_REPORT_DIR = REPORTS_DIR / "phase2b"


def load_insample_panel(path: Path | None = None) -> pd.DataFrame:
    """인샘플 패널만 로드 (OOS 접근 금지)."""
    path = path or PANEL_FEATURES_PATH
    df = pd.read_parquet(path)
    df = df[df["date"] <= INSAMPLE_END].copy()
    if df["date"].max() > INSAMPLE_END:
        raise RuntimeError("OOS data leaked into insample panel.")
    return df.sort_values(["symbol", "date"]).reset_index(drop=True)


def add_forward_returns(df: pd.DataFrame) -> pd.DataFrame:
    """§4.3 전방 수익률 컬럼 추가 (0원·거래정지일은 NaN)."""
    out = df.copy()
    g = out.groupby("symbol", observed=True)
    next_open = g["open"].shift(-1)
    next_close = g["close"].shift(-1)
    next2_open = g["open"].shift(-2)

    valid_close = out["close"] > 0
    valid_next_open = next_open > 0
    valid_next2_open = next2_open > 0

    out["fwd_overnight"] = np.where(
        valid_close & valid_next_open, next_open / out["close"] - 1, np.nan
    )
    out["fwd_intraday"] = np.where(
        valid_next_open, next_close / next_open - 1, np.nan
    )
    out["fwd_swing"] = np.where(
        valid_next_open & valid_next2_open, next2_open / next_open - 1, np.nan
    )
    return out


def z2_events(df: pd.DataFrame, return_col: str = "fwd_swing") -> pd.DataFrame:
    """유니버스 내 turnover_z60 >= 2 이벤트."""
    mask = (
        df["in_universe"]
        & ~df["is_halted"]
        & (df["turnover_z60"] >= 2)
        & np.isfinite(df[return_col])
    )
    return df.loc[mask].copy()


def z2_events_overnight(df: pd.DataFrame) -> pd.DataFrame:
    """Phase 2b: fwd_overnight 유효한 z2 이벤트."""
    return z2_events(df, return_col="fwd_overnight")


def add_ignition_groups(events: pd.DataFrame) -> pd.DataFrame:
    """첫 점화 / 재점화 그룹 라벨."""
    base = events.copy()
    full = base.sort_values(["symbol", "date"])
    z2_flag = (full["turnover_z60"] >= 2).astype(int)
    full["z2_prior_20"] = (
        full.groupby("symbol", observed=True)[z2_flag.name]
        .transform(lambda s: s.shift(1).rolling(20, min_periods=20).sum())
    )
    full["is_first_ignition"] = full["z2_prior_20"].fillna(0) == 0
    full["is_re_ignition"] = full["z2_prior_20"].fillna(0) > 0
    return full


def add_days_since_last_z2(events: pd.DataFrame) -> pd.DataFrame:
    """마지막 z>=2 이후 경과 거래일."""
    parts = []
    for _, grp in events.groupby("symbol", observed=True):
        grp = grp.sort_values("date").copy()
        days = []
        last_pos = None
        positions = grp.index.tolist()
        for pos_i, idx in enumerate(positions):
            if grp.at[idx, "turnover_z60"] >= 2:
                if last_pos is None:
                    days.append(np.nan)
                else:
                    days.append(pos_i - last_pos)
                last_pos = pos_i
            else:
                days.append(np.nan)
        grp["days_since_last_z2"] = days
        parts.append(grp)
    return pd.concat(parts).sort_values(["date", "symbol"])


def days_since_bin(days: float) -> str | None:
    if pd.isna(days):
        return None
    d = int(days)
    if 1 <= d <= 5:
        return "1-5"
    if 6 <= d <= 10:
        return "6-10"
    if 11 <= d <= 15:
        return "11-15"
    if 16 <= d <= 20:
        return "16-20"
    if d >= 21:
        return "21+"
    return None


def add_signal_day_return(df: pd.DataFrame) -> pd.DataFrame:
    """신호일 당일 수익률 close(D)/close(D-1)-1."""
    out = df.copy()
    prev = out.groupby("symbol", observed=True)["close"].shift(1)
    out["signal_day_return"] = np.where(prev > 0, out["close"] / prev - 1, np.nan)
    return out


def build_kospi_regime(panel: pd.DataFrame) -> pd.DataFrame:
    """KOSPI 시총가중 일별 수익률 → 20일 이평 대비 상/하 레짐 (date 단위)."""
    kospi = panel.loc[panel["market"] == "KOSPI", ["date", "symbol", "close", "market_cap"]].copy()
    kospi["prev_close"] = kospi.groupby("symbol", observed=True)["close"].shift(1)
    kospi["ret"] = np.where(kospi["prev_close"] > 0, kospi["close"] / kospi["prev_close"] - 1, np.nan)
    kospi = kospi.dropna(subset=["ret", "market_cap"])
    kospi["wret"] = kospi["ret"] * kospi["market_cap"]
    daily = kospi.groupby("date")["wret"].sum() / kospi.groupby("date")["market_cap"].sum()
    daily = daily.sort_index()
    level = (1 + daily).cumprod()
    ma20 = level.rolling(20, min_periods=20).mean()
    regime = np.where(level > ma20, "above_ma20", "below_ma20")
    regime = pd.Series(regime, index=daily.index, name="kospi_regime")
    regime.iloc[:19] = np.nan
    return regime.reset_index().rename(columns={"index": "date"})


def breakout_events(df: pd.DataFrame, return_col: str = "fwd_swing") -> pd.DataFrame:
    """close(D) > high(D-1) 돌파 이벤트."""
    out = df.copy()
    out["high_lag1"] = out.groupby("symbol", observed=True)["high"].shift(1)
    out["dryup_lag1"] = out.groupby("symbol", observed=True)["dryup"].shift(1)
    mask = (
        out["in_universe"]
        & ~out["is_halted"]
        & (out["close"] > out["high_lag1"])
        & out["dryup_lag1"].notna()
        & np.isfinite(out[return_col])
    )
    return out.loc[mask].copy()
