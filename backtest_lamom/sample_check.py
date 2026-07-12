"""샘플 검증 — 소수 종목·짧은 기간으로 신호/체결 스모크 테스트.

실행:
  python -m backtest_lamom.sample_check
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backtest_lamom.engine import (
    StrategyParams,
    build_panel,
    generate_signals,
    load_symbol_frame,
    list_symbols,
    simulate_bankroll,
    _trading_calendar,
)
from backtest_lamom.engine import ARCHIVE_BASE
import pandas as pd


def main() -> None:
    archive = ARCHIVE_BASE
    merged = archive / "merged"
    features = archive / "features"
    # 유동성 큰 종목 위주 샘플
    prefer = ["005930", "000660", "035420", "005380", "051910", "006400", "035720", "068270", "207940", "005490"]
    symbols = [s for s in prefer if (merged / f"{s}.json").exists()]
    if len(symbols) < 5:
        symbols = list_symbols(merged)[:30]

    start, end = "2024-01-01", "2024-06-30"
    load_from = pd.Timestamp(start) - pd.Timedelta(days=80)
    end_ts = pd.Timestamp(end)

    frames = {}
    for sym in symbols:
        df = load_symbol_frame(sym, merged, features, load_from, end_ts)
        if df is not None:
            df["name"] = sym
            frames[sym] = df
    print(f"샘플 종목 {len(frames)}: {sorted(frames)}")

    for strat in ("la_mom", "or_rev"):
        # 샘플은 필터 완화 (소수 종목)
        p = StrategyParams(
            strategy=strat,
            start=start,
            end=end,
            min_mcap=10_000_000_000.0,
            min_trading_value=1_000_000_000.0,
            rv_min=1.2 if strat == "la_mom" else 1.5,
            tvr_min=0.3,
            rev_tvr_min=0.3,
            rev_r1_min=-0.05,
            verbose=False,
        )
        panel = build_panel(frames, p)
        sigs = generate_signals(panel, p)
        days = _trading_calendar(panel, start, end)
        executed, eq, final_br = simulate_bankroll(sigs, days, p)
        print(
            f"[{strat}] 신호 {len(sigs)} · 체결 {len(executed)} · "
            f"최종뱅크롤 {final_br:,.0f} · equity일 {len(eq)}"
        )
        if sigs[:3]:
            for s in sigs[:3]:
                print(
                    f"  {s['signal_date']} {s['ticker']} score={s['score']:.2f} "
                    f"buy={s['buy_price']:.0f} sell={s['sell_price']:.0f}"
                )

    print("샘플 검증 완료 (신호 0이어도 소수 종목·완화필터에서는 정상일 수 있음)")


if __name__ == "__main__":
    main()
