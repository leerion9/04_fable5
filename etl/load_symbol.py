"""종목 단위 merged JSON + features parquet 로드 및 정합성 플래그."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from etl.config import CORP_ACTION_WINDOW, FEATURES_DIR, MERGED_DIR, PRICE_LIMIT


def _expand_corp_action_window(flags: np.ndarray, window: int) -> np.ndarray:
    """분할/감자 의심일 전후 window 거래일 구간 플래그."""
    invalid = np.zeros(len(flags), dtype=bool)
    for pos in np.flatnonzero(flags):
        start = max(0, pos - window)
        end = min(len(flags), pos + window + 1)
        invalid[start:end] = True
    return invalid


def load_symbol(symbol: str) -> pd.DataFrame | None:
    """단일 종목 패널 행 반환. features 없으면 None."""
    json_path = MERGED_DIR / f"{symbol}.json"
    feat_path = FEATURES_DIR / f"{symbol}.parquet"
    if not json_path.exists() or not feat_path.exists():
        return None

    with open(json_path, encoding="utf-8") as f:
        payload = json.load(f)

    bars = pd.DataFrame(payload["bars"])
    if bars.empty:
        return None

    bars = bars.sort_values("date").reset_index(drop=True)
    bars["date"] = bars["date"].astype(np.int32)
    bars = bars.drop_duplicates(subset=["date"], keep="last")

    feats = pd.read_parquet(feat_path)
    feats = feats.reset_index()
    required = {"date", "trading_value", "market_cap", "market"}
    if not required.issubset(feats.columns):
        return None

    feats["date"] = feats["date"].astype(np.int32)
    feats = feats.drop_duplicates(subset=["date"], keep="last")

    df = bars.merge(
        feats[["date", "trading_value", "market_cap", "market"]],
        on="date",
        how="inner",
    )
    if df.empty:
        return None

    df["symbol"] = symbol
    df["is_halted"] = df["volume"] == 0

    prev_close = df["close"].shift(1)
    df["daily_return"] = np.where(prev_close > 0, df["close"] / prev_close - 1, np.nan)
    df["corp_action_suspect"] = df["daily_return"].abs() > PRICE_LIMIT

    df["volume_signal_invalid"] = _expand_corp_action_window(
        df["corp_action_suspect"].fillna(False).to_numpy(),
        CORP_ACTION_WINDOW,
    )

    return df


def iter_symbols() -> list[str]:
    """merged JSON 기준 종목 코드 목록."""
    return sorted(p.stem for p in MERGED_DIR.glob("*.json"))
