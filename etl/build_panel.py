"""통합 패널 구축."""

from __future__ import annotations

import pandas as pd

from etl.load_symbol import iter_symbols, load_symbol


def build_base_panel(symbols: list[str] | None = None) -> pd.DataFrame:
    """모든 종목 base panel concat."""
    if symbols is None:
        symbols = iter_symbols()

    frames: list[pd.DataFrame] = []
    skipped = 0
    for i, symbol in enumerate(symbols, start=1):
        df = load_symbol(symbol)
        if df is None:
            skipped += 1
            continue
        frames.append(df)
        if i % 500 == 0:
            print(f"  loaded {i}/{len(symbols)} symbols...")

    if not frames:
        raise RuntimeError("No symbol data loaded.")

    panel = pd.concat(frames, ignore_index=True)
    panel = panel.sort_values(["date", "symbol"]).reset_index(drop=True)

    panel["symbol"] = panel["symbol"].astype("category")
    panel["market"] = panel["market"].astype("category")

    print(f"  skipped (no features): {skipped}")
    return panel
