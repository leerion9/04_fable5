"""Phase 2 검증: OOS 미사용, 전방 수익률, 기본 통계 sanity check."""

from __future__ import annotations

import sys

import numpy as np
import pandas as pd

from etl.config import INSAMPLE_END, PANEL_FEATURES_PATH
from research.common import add_forward_returns, load_insample_panel


def run_phase2_sanity_checks() -> list[str]:
    errors: list[str] = []

    raw = pd.read_parquet(PANEL_FEATURES_PATH)
    if (raw["date"] > INSAMPLE_END).sum() == 0:
        errors.append("panel has no OOS rows (unexpected for full panel file)")

    panel = load_insample_panel()
    if panel["date"].max() > INSAMPLE_END:
        errors.append("insample filter failed")
    if panel["date"].min() < 20200102:
        errors.append("unexpected min date")

    panel = add_forward_returns(panel)
    for col in ["fwd_overnight", "fwd_intraday", "fwd_swing"]:
        na_rate = panel[col].isna().mean()
        if na_rate > 0.05:
            errors.append(f"{col} NA rate too high: {na_rate:.2%}")

    # spot check: overnight + intraday ≈ close-to-close
    sample = panel.dropna(subset=["fwd_overnight", "fwd_intraday"]).head(10000)
    cc = sample.groupby("symbol", observed=True)["close"].shift(-1) / sample["close"] - 1
    recon = (1 + sample["fwd_overnight"]) * (1 + sample["fwd_intraday"]) - 1
    diff = (recon - cc).abs().median()
    if diff > 1e-6:
        errors.append(f"forward return identity check failed: median diff {diff}")

    z2 = panel.loc[panel["in_universe"] & (panel["turnover_z60"] >= 2)]
    if len(z2) < 1000:
        errors.append(f"z2 events too few: {len(z2)}")

    return errors


def main() -> int:
    errors = run_phase2_sanity_checks()
    if errors:
        for e in errors:
            print(f"FAIL: {e}")
        return 1
    print("Phase 2 sanity checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
