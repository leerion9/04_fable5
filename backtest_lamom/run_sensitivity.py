"""필터 민감도 / 조건 스윕 백테스트 + 비교 PPT.

프레임·패널은 1회만 로드하고, PRESET별 파라미터만 바꿔 재실행.

실행:
  python -m backtest_lamom.run_sensitivity --preset filter_sweep
  python -m backtest_lamom.run_sensitivity --preset strategy_compare
  python -m backtest_lamom.run_sensitivity --list
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backtest_lamom.engine import (
    StrategyParams,
    build_panel,
    load_frames,
    override_params,
    run_backtest,
)
from backtest_lamom.report_ppt import build_compare_ppt

# ---------------------------------------------------------------------------
# PRESETS — over 에 StrategyParams 필드만
# ---------------------------------------------------------------------------
PRESETS: dict[str, dict] = {
    "structure_sweep": {
        "subtitle": "체결 구조 변경 (진입·청산 타이밍) · LA-MOM / OR-REV",
        "out": "lamom_structure_sweep.pptx",
        "base_strategy": "la_mom",
        "sets": [
            {
                "key": "la_t1o_t2o",
                "name": "LA-MOM · T+1시가→T+2시가 (기본)",
                "short": "LA\nT+1o→T+2o",
                "sub": "1박 스윙 (기존 기본)",
                "over": {"strategy": "la_mom", "trade_mode": "t1o_t2o"},
            },
            {
                "key": "la_t1o_t1c",
                "name": "LA-MOM · T+1시가→T+1종가",
                "short": "LA\n당일청산",
                "sub": "익일 시가 매수 후 당일 종가 청산",
                "over": {"strategy": "la_mom", "trade_mode": "t1o_t1c"},
            },
            {
                "key": "la_tc_t1o",
                "name": "LA-MOM · T종가→T+1시가",
                "short": "LA\n갭",
                "sub": "신호일 종가 매수 → 익일 시가 매도",
                "over": {"strategy": "la_mom", "trade_mode": "tc_t1o"},
            },
            {
                "key": "la_t1o_t2c",
                "name": "LA-MOM · T+1시가→T+2종가",
                "short": "LA\nT+2종가",
                "sub": "1박 후 종가 청산",
                "over": {"strategy": "la_mom", "trade_mode": "t1o_t2c"},
            },
            {
                "key": "or_t1o_t2o",
                "name": "OR-REV · T+1시가→T+2시가",
                "short": "OR\nT+1o→T+2o",
                "sub": "과매도 반등 · 1박",
                "over": {"strategy": "or_rev", "trade_mode": "t1o_t2o"},
            },
            {
                "key": "or_t1o_t1c",
                "name": "OR-REV · T+1시가→T+1종가",
                "short": "OR\n당일청산",
                "sub": "과매도 반등 · 당일 청산",
                "over": {"strategy": "or_rev", "trade_mode": "t1o_t1c"},
            },
            {
                "key": "or_tc_t1o",
                "name": "OR-REV · T종가→T+1시가",
                "short": "OR\n갭",
                "sub": "급락일 종가 매수 → 익일 시가",
                "over": {"strategy": "or_rev", "trade_mode": "tc_t1o"},
            },
            {
                "key": "or_t1o_t2c",
                "name": "OR-REV · T+1시가→T+2종가",
                "short": "OR\nT+2종가",
                "sub": "과매도 반등 · T+2 종가 청산",
                "over": {"strategy": "or_rev", "trade_mode": "t1o_t2c"},
            },
        ],
    },
    "strategy_compare": {
        "subtitle": "LA-MOM vs OR-REV (동일 유니버스·비용·슬롯)",
        "out": "lamom_strategy_compare.pptx",
        "sets": [
            {
                "key": "la_mom",
                "name": "LA-MOM 기본",
                "short": "LA-MOM",
                "sub": "유동성 가중 모멘텀",
                "over": {"strategy": "la_mom"},
            },
            {
                "key": "or_rev",
                "name": "OR-REV 기본",
                "short": "OR-REV",
                "sub": "과매도 반등",
                "over": {"strategy": "or_rev"},
            },
        ],
    },
    "filter_sweep": {
        "subtitle": "LA-MOM 유동성 필터 민감도 (시총·거래대금·RV·TVR)",
        "out": "lamom_filter_sweep.pptx",
        "base_strategy": "la_mom",
        "sets": [
            {
                "key": "base",
                "name": "기본 (시총1천억·대금50억·RV2·TVR0.7)",
                "short": "기본",
                "sub": "min_mcap=1000억, min_tv=50억, rv≥2, tvr≥0.7",
                "over": {},
            },
            {
                "key": "mcap500",
                "name": "시총 완화 500억",
                "short": "시총\n500억",
                "sub": "min_mcap=500억",
                "over": {"min_mcap": 50_000_000_000.0},
            },
            {
                "key": "mcap3000",
                "name": "시총 강화 3,000억",
                "short": "시총\n3000억",
                "sub": "min_mcap=3000억",
                "over": {"min_mcap": 300_000_000_000.0},
            },
            {
                "key": "tv30",
                "name": "거래대금 완화 30억",
                "short": "대금\n30억",
                "sub": "min_trading_value=30억",
                "over": {"min_trading_value": 3_000_000_000.0},
            },
            {
                "key": "tv100",
                "name": "거래대금 강화 100억",
                "short": "대금\n100억",
                "sub": "min_trading_value=100억",
                "over": {"min_trading_value": 10_000_000_000.0},
            },
            {
                "key": "rv15",
                "name": "RV≥1.5 완화",
                "short": "RV\n1.5",
                "sub": "rv_min=1.5",
                "over": {"rv_min": 1.5},
            },
            {
                "key": "rv30",
                "name": "RV≥3.0 강화",
                "short": "RV\n3.0",
                "sub": "rv_min=3.0",
                "over": {"rv_min": 3.0},
            },
            {
                "key": "tvr05",
                "name": "TVR≥0.5 완화",
                "short": "TVR\n0.5",
                "sub": "tvr_min=0.5",
                "over": {"tvr_min": 0.5},
            },
            {
                "key": "tvr08",
                "name": "TVR≥0.8 강화",
                "short": "TVR\n0.8",
                "sub": "tvr_min=0.8",
                "over": {"tvr_min": 0.8},
            },
        ],
    },
    "r1_cap_sweep": {
        "subtitle": "LA-MOM R1 상한(과열 캡) 민감도",
        "out": "lamom_r1_cap_sweep.pptx",
        "base_strategy": "la_mom",
        "sets": [
            {
                "key": "r1_10",
                "name": "R1≤10%",
                "short": "R1\n10%",
                "sub": "r1_max=0.10",
                "over": {"r1_max": 0.10},
            },
            {
                "key": "base",
                "name": "R1≤15% (기본)",
                "short": "R1\n15%",
                "sub": "r1_max=0.15",
                "over": {"r1_max": 0.15},
            },
            {
                "key": "r1_20",
                "name": "R1≤20%",
                "short": "R1\n20%",
                "sub": "r1_max=0.20",
                "over": {"r1_max": 0.20},
            },
            {
                "key": "r1_none",
                "name": "R1 상한 없음(50%)",
                "short": "R1\n무제한",
                "sub": "r1_max=0.50 (사실상 캡 완화)",
                "over": {"r1_max": 0.50},
            },
        ],
    },
    "or_rev_sweep": {
        "subtitle": "OR-REV 급락 깊이·유동성 민감도",
        "out": "orrev_filter_sweep.pptx",
        "base_strategy": "or_rev",
        "sets": [
            {
                "key": "base",
                "name": "기본 (R1≤-12%, RV≥2, TVR≥0.6)",
                "short": "기본",
                "sub": "rev_r1_min=-0.12",
                "over": {},
            },
            {
                "key": "drop8",
                "name": "급락 완화 R1≤-8%",
                "short": "R1\n-8%",
                "sub": "rev_r1_min=-0.08",
                "over": {"rev_r1_min": -0.08},
            },
            {
                "key": "drop15",
                "name": "급락 강화 R1≤-15%",
                "short": "R1\n-15%",
                "sub": "rev_r1_min=-0.15",
                "over": {"rev_r1_min": -0.15},
            },
            {
                "key": "rv30",
                "name": "RV≥3.0",
                "short": "RV\n3.0",
                "sub": "rev_rv_min=3.0",
                "over": {"rev_rv_min": 3.0},
            },
            {
                "key": "tv100",
                "name": "대금≥100억",
                "short": "대금\n100억",
                "sub": "min_trading_value=100억",
                "over": {"min_trading_value": 10_000_000_000.0},
            },
        ],
    },
}


def _parse() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="LA-MOM sensitivity presets")
    p.add_argument("--preset", default="filter_sweep", help="PRESETS 키")
    p.add_argument("--list", action="store_true", help="프리셋 목록")
    p.add_argument("--start", default="2020-01-01")
    p.add_argument("--end", default="2026-05-31")
    p.add_argument("--output-dir", default=str(Path(__file__).resolve().parent / "output"))
    p.add_argument("--no-ppt", action="store_true")
    p.add_argument("--quiet", action="store_true")
    p.add_argument(
        "--cost",
        type=float,
        default=1.0,
        help="왕복 비용 %% (예: 1.0=1%%, 0.2=0.2%%)",
    )
    return p.parse_args()


def main() -> None:
    args = _parse()
    if args.list:
        for k, v in PRESETS.items():
            print(f"{k}: {len(v['sets'])} sets → {v['out']}")
            for s in v["sets"]:
                print(f"  - {s['key']}: {s['name']}")
        return

    if args.preset not in PRESETS:
        raise SystemExit(f"unknown preset: {args.preset}. use --list")

    preset = PRESETS[args.preset]
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cost_total = args.cost / 100.0
    cost_tag = f"{args.cost:g}".replace(".", "p")

    base_strat = preset.get("base_strategy", "la_mom")
    base = StrategyParams(
        strategy=base_strat,
        start=args.start,
        end=args.end,
        cost_total=cost_total,
        verbose=not args.quiet,
    )

    print(f"프레임 로드 (preset={args.preset})…")
    frames = load_frames(base)
    print("패널 구축…")
    panel = build_panel(frames, base)

    packed: list[dict] = []
    summary_rows: list[dict] = []

    for spec in preset["sets"]:
        over = dict(spec.get("over") or {})
        if "strategy" not in over:
            over["strategy"] = base_strat
        p = override_params(base, over)
        p = override_params(p, {"verbose": not args.quiet, "cost_total": cost_total})
        print(f"\n>>> 세트 {spec['key']}: {spec['name']} (비용 {args.cost:g}%)")
        res = run_backtest(
            p,
            frames=frames,
            panel=panel,
            output_dir=out_dir / f"{args.preset}_c{cost_tag}" / spec["key"],
        )
        if not res:
            print("  (결과 없음)")
            continue
        packed.append(
            {
                "key": spec["key"],
                "name": spec["name"],
                "short": spec["short"],
                "sub": spec.get("sub", ""),
                "res": res,
            }
        )
        bk = res.get("bankroll") or {}
        summary_rows.append(
            {
                "key": spec["key"],
                "name": spec["name"],
                "trades": bk.get("trades"),
                "win_rate": bk.get("win_rate"),
                "cagr": bk.get("cagr"),
                "mdd": bk.get("mdd"),
                "final_bankroll": bk.get("final_bankroll"),
            }
        )

    summary_path = out_dir / f"{args.preset}_cost{cost_tag}pct_summary.json"
    summary_path.write_text(json.dumps(summary_rows, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"요약 JSON: {summary_path}")

    if not args.no_ppt and packed:
        out_name = preset["out"]
        if args.cost != 1.0:
            stem = Path(out_name).stem
            out_name = f"{stem}_cost{cost_tag}pct.pptx"
        path = build_compare_ppt(
            packed,
            out_name=out_name,
            subtitle=f"{preset['subtitle']} · 비용 {args.cost:g}%",
            chart_tag=f"{args.preset}_c{cost_tag}",
        )
        print(f"PPT 저장: {path}")


if __name__ == "__main__":
    main()
