"""Phase 2b 사전 고정 비닝 축 (§6.5.2). 경계 변경 금지."""

from __future__ import annotations

import numpy as np
import pandas as pd

RETURN_COL = "fwd_overnight"
GROSS_MIN_BP = 50
REALISTIC_COST = 0.0025
CONSERVATIVE_COST = 0.0035

# 1차원 비닝 축 (순서 고정)
AXIS_ORDER = [
    "mcap_quintile",
    "market",
    "clv",
    "signal_return",
    "z_strength",
    "first_ignition",
    "kospi_regime",
]


def signal_return_bin(ret: float) -> str | None:
    if pd.isna(ret):
        return None
    if ret < 0:
        return "negative"
    if ret < 0.05:
        return "0-5%"
    if ret < 0.10:
        return "5-10%"
    if ret < 0.20:
        return "10-20%"
    return "20%+"


def clv_bin(clv: float) -> str | None:
    if pd.isna(clv):
        return None
    if clv < 0.4:
        return "<0.4"
    if clv < 0.7:
        return "0.4-0.7"
    return ">=0.7"


def z_strength_bin(z: float) -> str | None:
    if pd.isna(z):
        return None
    if z < 3:
        return "2-3"
    if z < 5:
        return "3-5"
    return "5+"


def mcap_quintile_bin(rank: float) -> str | None:
    if pd.isna(rank):
        return None
    q = int(np.ceil(rank * 5))
    q = min(max(q, 1), 5)
    return f"Q{q}"


def assign_axis_bins(events: pd.DataFrame) -> pd.DataFrame:
    """§6.5.2 7개 축 라벨 부여."""
    out = events.copy()
    out["mcap_quintile"] = out["mcap_pct_rank"].map(mcap_quintile_bin)
    out["market"] = out["market"].astype(str)
    out["clv"] = out["clv"].map(clv_bin)
    out["signal_return"] = out["signal_day_return"].map(signal_return_bin)
    out["z_strength"] = out["turnover_z60"].map(z_strength_bin)
    out["first_ignition"] = np.where(out["is_first_ignition"], "first", "re")
    out["kospi_regime"] = out["kospi_regime"].astype(str)
    return out


def axis_bin_order(axis: str) -> list[str]:
    orders = {
        "mcap_quintile": [f"Q{i}" for i in range(1, 6)],
        "market": ["KOSPI", "KOSDAQ"],
        "clv": ["<0.4", "0.4-0.7", ">=0.7"],
        "signal_return": ["negative", "0-5%", "5-10%", "10-20%", "20%+"],
        "z_strength": ["2-3", "3-5", "5+"],
        "first_ignition": ["first", "re"],
        "kospi_regime": ["below_ma20", "above_ma20"],
    }
    return orders[axis]


def add_dryup_quintile(events: pd.DataFrame) -> pd.DataFrame:
    out = events.copy()
    out["dryup_q"] = pd.qcut(
        out["dryup"].rank(method="first"),
        5,
        labels=[f"Q{i}" for i in range(1, 6)],
        duplicates="drop",
    )
    return out
