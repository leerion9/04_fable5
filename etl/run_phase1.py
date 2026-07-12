"""Phase 1 ETL 실행 진입점."""

from __future__ import annotations

import sys
import time

import pyarrow as pa
import pyarrow.parquet as pq

from etl.build_panel import build_base_panel
from etl.config import (
    OUTPUT_DIR,
    PANEL_BASE_PATH,
    PANEL_FEATURES_PATH,
    REPORTS_DIR,
    VALIDATION_REPORT_PATH,
)
from etl.validate import write_validation_report
from features.compute import compute_features

BASE_COLS = [
    "date",
    "symbol",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "trading_value",
    "market_cap",
    "market",
]


def _write_parquet_by_year(df, path) -> None:
    """연도별 row-group parquet 저장."""
    path.parent.mkdir(parents=True, exist_ok=True)
    years = sorted(df["date"].astype(str).str[:4].unique())
    table = pa.Table.from_pandas(df, preserve_index=False)
    year_col = df["date"].astype(str).str[:4].to_numpy()

    writer = None
    for year in years:
        mask = year_col == year
        chunk = table.filter(pa.array(mask))
        if writer is None:
            writer = pq.ParquetWriter(path, chunk.schema, compression="snappy")
        writer.write_table(chunk)
    if writer:
        writer.close()


def main() -> int:
    t0 = time.perf_counter()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    print("[1/4] Base panel build...")
    panel = build_base_panel()
    base = panel[BASE_COLS].copy()
    print(f"  rows: {len(base):,}, symbols: {base['symbol'].nunique():,}")

    print("[2/4] Write panel_base.parquet...")
    _write_parquet_by_year(base, PANEL_BASE_PATH)

    print("[3/4] Compute derived features...")
    featured = compute_features(panel)
    print(f"  columns: {len(featured.columns)}")

    print("[4/4] Write panel_features.parquet...")
    _write_parquet_by_year(featured, PANEL_FEATURES_PATH)

    report = write_validation_report(featured, VALIDATION_REPORT_PATH)
    elapsed = time.perf_counter() - t0
    print(f"\nDone in {elapsed:.1f}s")
    print(f"  {PANEL_BASE_PATH}")
    print(f"  {PANEL_FEATURES_PATH}")
    print(f"  {VALIDATION_REPORT_PATH}")
    print("\n" + report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
