"""기본 백테스트: LA-MOM + OR-REV → CSV/JSON + PPT.

실행:
  cd c:\\cursor\\04_fable5
  $env:PYTHONIOENCODING='utf-8'
  python -m backtest_lamom.run_baseline
  python -m backtest_lamom.run_baseline --start 2020-01-01 --end 2026-05-31
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# 패키지 외부 실행 대비
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backtest_lamom.engine import StrategyParams, override_params, run_both_baselines, run_backtest
from backtest_lamom.report_ppt import build_compare_ppt, build_single_ppt


def _parse() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="LA-MOM / OR-REV baseline + PPT")
    p.add_argument("--start", default="2020-01-01")
    p.add_argument("--end", default="2026-05-31")
    p.add_argument("--strategy", choices=["la_mom", "or_rev", "both"], default="both")
    p.add_argument(
        "--output-dir",
        default=str(Path(__file__).resolve().parent / "output"),
    )
    p.add_argument("--no-ppt", action="store_true")
    p.add_argument("--quiet", action="store_true")
    p.add_argument("--min-mcap", type=float, default=100_000_000_000.0)
    p.add_argument("--min-trading-value", type=float, default=5_000_000_000.0)
    p.add_argument("--rv-min", type=float, default=2.0)
    p.add_argument("--tvr-min", type=float, default=0.7)
    p.add_argument(
        "--cost",
        type=float,
        default=1.0,
        help="왕복 비용 %% (예: 1.0=1%%, 0.2=0.2%%)",
    )
    return p.parse_args()


def main() -> None:
    args = _parse()
    out_dir = Path(args.output_dir)
    cost_total = args.cost / 100.0
    cost_tag = f"{args.cost:g}".replace(".", "p")
    over = {
        "min_mcap": args.min_mcap,
        "min_trading_value": args.min_trading_value,
        "rv_min": args.rv_min,
        "tvr_min": args.tvr_min,
        "cost_total": cost_total,
        "verbose": not args.quiet,
    }

    if args.strategy == "both":
        results = run_both_baselines(
            start=args.start,
            end=args.end,
            output_dir=out_dir,
            verbose=not args.quiet,
            overrides=over,
        )
        if not args.no_ppt and results:
            packed = []
            for key, name, short, sub in (
                ("la_mom", "LA-MOM 기본", "LA-MOM", "유동성 가중 모멘텀 · T+1시가→T+2시가"),
                ("or_rev", "OR-REV 기본", "OR-REV", "과매도 반등 · T+1시가→T+2시가"),
            ):
                if key in results and results[key]:
                    packed.append(
                        {"key": key, "name": name, "short": short, "sub": sub, "res": results[key]}
                    )
            if packed:
                path = build_compare_ppt(
                    packed,
                    out_name=f"lamom_orrev_baseline_cost{cost_tag}pct.pptx",
                    subtitle=f"본선 LA-MOM vs 대안 OR-REV · 뱅크롤 1억 복리 · 비용 {args.cost:g}%",
                    chart_tag=f"baseline_c{cost_tag}",
                )
                print(f"PPT 저장: {path}")
    else:
        p = override_params(
            StrategyParams(strategy=args.strategy, start=args.start, end=args.end),
            over,
        )
        res = run_backtest(p, output_dir=out_dir)
        if not args.no_ppt and res:
            title = "LA-MOM 백테스트" if args.strategy == "la_mom" else "OR-REV 백테스트"
            path = build_single_ppt(
                res,
                f"{args.strategy}_baseline_cost{cost_tag}pct.pptx",
                title=title,
                subtitle=f"00_archive 일봉 · 뱅크롤 1억 복리 · 비용 {args.cost:g}%",
            )
            print(f"PPT 저장: {path}")


if __name__ == "__main__":
    main()
