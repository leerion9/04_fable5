"""Phase 2 이벤트 스터디 실행: H1/H2/H3."""

from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from research.common import (
    PHASE2_REPORT_DIR,
    add_days_since_last_z2,
    add_forward_returns,
    add_ignition_groups,
    breakout_events,
    days_since_bin,
    load_insample_panel,
    z2_events,
)
from research.stats import (
    GateResult,
    clustered_welch_ttest,
    evaluate_gate,
    mann_whitney,
    monotonicity_check,
    paired_daily_ttest,
    year_effects,
)
from research.verify import run_phase2_sanity_checks


def _gate_text(label: str, gate: GateResult) -> list[str]:
    lines = [
        f"[{label} 게이트]",
        f"  통과: {'YES' if gate.passed else 'NO'}",
        f"  A: events={gate.n_events_a:,}, days={gate.n_days_a}",
        f"  B: events={gate.n_events_b:,}, days={gate.n_days_b}",
        f"  t-stat={gate.t_stat:.3f}, p={gate.p_value:.4g}, effect={gate.effect_bp:.1f}bp",
        f"  연도별 효과(bp): {gate.year_signs}",
        f"  연도 부호 일치: {gate.year_sign_match}/4",
    ]
    if gate.failures:
        lines.append("  실패 사유:")
        for f in gate.failures:
            lines.append(f"    - {f}")
    return lines


def run_h1(events: pd.DataFrame) -> tuple[list[str], GateResult]:
    lines = ["=" * 50, "H1: 첫 점화 우위 (기각 시 전략 B 폐기)", "=" * 50]
    events = add_ignition_groups(events)

    first = events.loc[events["is_first_ignition"]]
    re = events.loc[events["is_re_ignition"]]
    lines.append(f"이벤트 총 {len(events):,} | 첫 점화 {len(first):,} | 재점화 {len(re):,}")

    gate = evaluate_gate(first, re, "fwd_swing", expect_a_gt_b=True)
    t, p, eff = clustered_welch_ttest(first, re)
    u, p_mw = mann_whitney(first, re, "fwd_swing")
    lines.append(f"1차 fwd_swing: t={t:.3f}, p={p:.4g}, effect={eff:.1f}bp, MW_p={p_mw:.4g}")
    lines.extend(_gate_text("H1 1차", gate))

    # 2차: 경과일 비닝 (첫 점화만)
    ev2 = add_days_since_last_z2(first)
    ev2["days_bin"] = ev2["days_since_last_z2"].map(days_since_bin)
    bin_order = ["1-5", "6-10", "11-15", "16-20", "21+"]
    bin_stats = (
        ev2.groupby("days_bin")["fwd_swing"]
        .agg(["count", "mean"])
        .reindex(bin_order)
    )
    bin_stats["mean_bp"] = bin_stats["mean"] * 10_000
    lines.append("\n2차 경과일 비닝 (첫 점화, fwd_swing 평균 bp):")
    for b in bin_order:
        row = bin_stats.loc[b]
        if pd.notna(row["mean"]):
            lines.append(f"  {b}: n={int(row['count']):,}, mean={row['mean_bp']:.1f}bp")
    mono = monotonicity_check(bin_stats["mean_bp"])
    lines.append(f"  단조증가: {'YES' if mono else 'NO'}")

    # 3차: 시총 5분위 (첫 점화)
    first = first.copy()
    first["mcap_q"] = pd.qcut(
        first["mcap_pct_rank"].rank(method="first"),
        5,
        labels=[f"Q{i}" for i in range(1, 6)],
    )
    q_stats = first.groupby("mcap_q", observed=True)["fwd_swing"].agg(["count", "mean"])
    q_stats["mean_bp"] = q_stats["mean"] * 10_000
    lines.append("\n3차 시총 5분위 (첫 점화, fwd_swing bp):")
    for q, row in q_stats.iterrows():
        lines.append(f"  {q}: n={int(row['count']):,}, mean={row['mean_bp']:.1f}bp")

    return lines, gate


def run_h2(events: pd.DataFrame) -> list[str]:
    lines = ["=" * 50, "H2: 오버나잇 수익 집중", "=" * 50]
    lines.append(f"이벤트 수: {len(events):,}")

    t, p = paired_daily_ttest(events, "fwd_overnight", "fwd_intraday")
    daily_on = events.groupby("date")["fwd_overnight"].mean()
    daily_in = events.groupby("date")["fwd_intraday"].mean()
    effect_bp = (daily_on.mean() - daily_in.mean()) * 10_000
    lines.append(
        f"일별 클러스터 대응 t-test: t={t:.3f}, p={p:.4g}, "
        f"overnight-intraday={effect_bp:.1f}bp"
    )
    lines.append(f"  overnight mean={daily_on.mean()*10000:.1f}bp, "
                   f"intraday mean={daily_in.mean()*10000:.1f}bp")

    events = events.copy()
    events["year"] = events["date"].astype(str).str[:4].astype(int)
    lines.append("\n연도별 (이벤트 평균 bp):")
    for year in sorted(events["year"].unique()):
        sub = events.loc[events["year"] == year]
        on = sub["fwd_overnight"].mean() * 10_000
        intra = sub["fwd_intraday"].mean() * 10_000
        lines.append(f"  {year}: overnight={on:.1f}, intraday={intra:.1f}, diff={on-intra:.1f}")

    if effect_bp > 0:
        lines.append("\n해석: 오버나잇 수익 우세 → 데이/스윙 청산 설계와 정합")
    else:
        lines.append("\n해석: 장중 수익 우세 → 청산 로직 재검토 필요")
    return lines


def run_h3(df: pd.DataFrame) -> tuple[list[str], GateResult]:
    lines = ["=" * 50, "H3: 고갈 후 돌파 우위 (기각 시 전략 A 폐기)", "=" * 50]
    ev = breakout_events(df)
    lines.append(f"돌파 이벤트: {len(ev):,}")

    ev = ev.copy()
    ev["dryup_q"] = pd.qcut(
        ev["dryup_lag1"].rank(method="first"),
        5,
        labels=[f"Q{i}" for i in range(1, 6)],
        duplicates="drop",
    )
    q_stats = ev.groupby("dryup_q", observed=True)["fwd_swing"].agg(["count", "mean"])
    q_stats["mean_bp"] = q_stats["mean"] * 10_000
    lines.append("\ndryup 5분위 fwd_swing (Q1=고갈, Q5=비고갈):")
    for q, row in q_stats.iterrows():
        lines.append(f"  {q}: n={int(row['count']):,}, mean={row['mean_bp']:.1f}bp")

    low = ev.loc[ev["dryup_q"] == "Q1"]
    high = ev.loc[ev["dryup_q"] == "Q5"]
    gate = evaluate_gate(low, high, "fwd_swing", expect_a_gt_b=True)
    t, p, eff = clustered_welch_ttest(low, high)
    u, p_mw = mann_whitney(low, high, "fwd_swing")
    lines.append(f"\nQ1 vs Q5: t={t:.3f}, p={p:.4g}, effect={eff:.1f}bp, MW_p={p_mw:.4g}")
    mono = monotonicity_check(q_stats["mean_bp"])
    lines.append(f"5분위 단조증가 (고갈→고수익): {'YES' if mono else 'NO'}")
    lines.extend(_gate_text("H3", gate))
    return lines, gate


def main() -> int:
    t0 = time.perf_counter()
    PHASE2_REPORT_DIR.mkdir(parents=True, exist_ok=True)

    print("[0/3] Sanity checks...")
    errors = run_phase2_sanity_checks()
    if errors:
        for e in errors:
            print(f"  FAIL: {e}")
        return 1
    print("  OK")

    print("[1/3] Load panel + forward returns...")
    panel = load_insample_panel()
    panel = add_forward_returns(panel)
    z2 = z2_events(panel)

    print("[2/3] Run H1/H2/H3...")
    all_lines = [
        "Phase 2 이벤트 스터디 리포트",
        f"인샘플: {panel['date'].min()} ~ {panel['date'].max()}",
        f"행 수: {len(panel):,}, z2 이벤트: {len(z2):,}",
        "",
    ]

    h1_lines, h1_gate = run_h1(z2)
    h2_lines = run_h2(z2)
    h3_lines, h3_gate = run_h3(panel)

    all_lines.extend(h1_lines)
    all_lines.append("")
    all_lines.extend(h2_lines)
    all_lines.append("")
    all_lines.extend(h3_lines)
    all_lines.extend(
        [
            "",
            "=" * 50,
            "Phase 2 종합 판정",
            "=" * 50,
            f"H1 (전략 B 전제): {'통과' if h1_gate.passed else '기각'}",
            f"H3 (전략 A 전제): {'통과' if h3_gate.passed else '기각'}",
            "H2: 청산 로직 참고 (게이트 기각 없음)",
        ]
    )

    if not h1_gate.passed:
        all_lines.append("→ Phase 3 (전략 B) 진행 금지")
    if not h3_gate.passed:
        all_lines.append("→ Phase 4 (전략 A) 진행 금지")

    report_path = PHASE2_REPORT_DIR / "phase2_event_study.txt"
    summary_path = PHASE2_REPORT_DIR / "phase2_gate_summary.txt"
    text = "\n".join(all_lines)
    report_path.write_text(text, encoding="utf-8")

    summary = "\n".join(
        [
            f"H1_pass={h1_gate.passed}",
            f"H3_pass={h3_gate.passed}",
            f"H1_effect_bp={h1_gate.effect_bp:.2f}",
            f"H3_effect_bp={h3_gate.effect_bp:.2f}",
        ]
    )
    summary_path.write_text(summary, encoding="utf-8")

    elapsed = time.perf_counter() - t0
    print(f"[3/3] Done in {elapsed:.1f}s")
    print(f"  {report_path}")
    print(f"  {summary_path}")
    print("\n" + text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
