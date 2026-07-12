"""Phase 1 검증 리포트 생성."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from etl.config import INSAMPLE_END


def write_validation_report(panel: pd.DataFrame, report_path: Path) -> str:
    """정합성 리포트 작성 후 경로 반환."""
    report_path.parent.mkdir(parents=True, exist_ok=True)

    year_counts = panel["date"].astype(str).str[:4].value_counts().sort_index()
    dup_check = panel.duplicated(subset=["date", "symbol"]).sum()

    lines = [
        "Phase 1 ETL 검증 리포트",
        "=" * 40,
        f"종목 수: {panel['symbol'].nunique():,}",
        f"총 행 수: {len(panel):,}",
        f"(date, symbol) 중복: {dup_check:,}",
        "",
        "연도별 행 수:",
    ]
    for year, cnt in year_counts.items():
        lines.append(f"  {year}: {cnt:,}")

    lines.extend(
        [
            "",
            "플래그 건수:",
            f"  is_halted (volume=0): {panel['is_halted'].sum():,}",
            f"  corp_action_suspect: {panel['corp_action_suspect'].sum():,}",
            f"  volume_signal_invalid: {panel['volume_signal_invalid'].sum():,}",
            "",
            "파생 피처 결측률 (주요):",
        ]
    )
    for col in ["turnover_z60", "dryup", "clv", "ma_spread"]:
        if col in panel.columns:
            na_pct = panel[col].isna().mean() * 100
            lines.append(f"  {col}: {na_pct:.2f}%")

    lines.extend(
        [
            "",
            f"유니버스 충족(in_universe=True): {panel['in_universe'].sum():,} "
            f"({panel['in_universe'].mean() * 100:.2f}%)",
            "",
            "인샘플 구간 (date <= 20231231):",
            f"  행 수: {(panel['date'] <= INSAMPLE_END).sum():,}",
            f"  OOS 행 수 (절대 분석 금지): {(panel['date'] > INSAMPLE_END).sum():,}",
            "",
            "date 범위:",
            f"  min: {panel['date'].min()}",
            f"  max: {panel['date'].max()}",
        ]
    )

    text = "\n".join(lines)
    report_path.write_text(text, encoding="utf-8")
    return text
