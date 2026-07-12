"""Phase 2b: 조건부 오버나잇 알파 이벤트 스터디 (§6.5)."""

from __future__ import annotations

import sys
import time
from collections import deque

import numpy as np
import pandas as pd

from research.common import (
    PHASE2B_REPORT_DIR,
    add_forward_returns,
    add_ignition_groups,
    add_signal_day_return,
    build_kospi_regime,
    breakout_events,
    load_insample_panel,
    z2_events_overnight,
)
from research.phase2b_bins import (
    AXIS_ORDER,
    CONSERVATIVE_COST,
    GROSS_MIN_BP,
    REALISTIC_COST,
    RETURN_COL,
    assign_axis_bins,
    axis_bin_order,
)
from research.stats import (
    GateResult,
    RegionGateResult,
    clustered_one_sample_ttest,
    clustered_welch_ttest,
    evaluate_gate,
    evaluate_region_gate,
    find_1d_continuous_regions,
    mann_whitney,
    monotonicity_check,
    rank_axes_for_2d,
    summarize_bin,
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


def _region_text(r: RegionGateResult) -> list[str]:
    lines = [
        f"  [{r.description}]",
        f"    통과: {'YES' if r.passed else 'NO'}",
        f"    events={r.n_events:,}, days={r.n_days}, gross={r.gross_mean_bp:.1f}bp, "
        f"net(0.25%)={r.net_mean_bp:.1f}bp, t={r.t_stat:.3f}",
        f"    연도(bp): {r.year_means_bp}, 부호일치={r.year_sign_match}/4, "
        f"2020기여={r.y2020_contrib_pct:.1f}%, tail1%={r.tail_bottom1pct_mean_bp:.0f}bp",
    ]
    if r.failures:
        for f in r.failures:
            lines.append(f"    - {f}")
    return lines


def run_h1_overnight(events: pd.DataFrame) -> tuple[list[str], GateResult]:
    lines = ["=" * 50, "§6.5.1 H1 재검정 (fwd_overnight)", "=" * 50]
    ev = add_ignition_groups(events)
    first = ev.loc[ev["is_first_ignition"]]
    re = ev.loc[ev["is_re_ignition"]]
    lines.append(f"이벤트 {len(ev):,} | 첫 점화 {len(first):,} | 재점화 {len(re):,}")

    gate = evaluate_gate(first, re, RETURN_COL, expect_a_gt_b=True)
    t, p, eff = clustered_welch_ttest(first, re, RETURN_COL)
    _, p_mw = mann_whitney(first, re, RETURN_COL)
    lines.append(f"첫 vs 재: t={t:.3f}, p={p:.4g}, effect={eff:.1f}bp, MW_p={p_mw:.4g}")
    t0, _, on_first = clustered_one_sample_ttest(first, RETURN_COL)
    t1, _, on_re = clustered_one_sample_ttest(re, RETURN_COL)
    lines.append(f"  첫 점화 overnight 단독: {on_first:.1f}bp (t={t0:.3f})")
    lines.append(f"  재점화 overnight 단독: {on_re:.1f}bp (t={t1:.3f})")
    lines.extend(_gate_text("H1 overnight", gate))
    return lines, gate


def run_h3_overnight(panel: pd.DataFrame) -> tuple[list[str], GateResult]:
    lines = ["=" * 50, "§6.5.1 H3 재검정 (fwd_overnight, dryup 5분위)", "=" * 50]
    ev = breakout_events(panel, return_col=RETURN_COL)
    ev = ev.copy()
    ev["dryup_q"] = pd.qcut(
        ev["dryup_lag1"].rank(method="first"),
        5,
        labels=[f"Q{i}" for i in range(1, 6)],
        duplicates="drop",
    )
    lines.append(f"돌파 이벤트: {len(ev):,}")

    q_stats = ev.groupby("dryup_q", observed=True)[RETURN_COL].agg(["count", "mean"])
    q_stats["mean_bp"] = q_stats["mean"] * 10_000
    lines.append("\ndryup 5분위 fwd_overnight (Q1=고갈):")
    for q, row in q_stats.iterrows():
        lines.append(f"  {q}: n={int(row['count']):,}, mean={row['mean_bp']:.1f}bp")

    low = ev.loc[ev["dryup_q"] == "Q1"]
    high = ev.loc[ev["dryup_q"] == "Q5"]
    gate = evaluate_gate(low, high, RETURN_COL, expect_a_gt_b=True)
    t, _, eff = clustered_welch_ttest(low, high, RETURN_COL)
    mono = monotonicity_check(q_stats["mean_bp"])
    lines.append(f"\nQ1 vs Q5: t={t:.3f}, effect={eff:.1f}bp, 단조: {'YES' if mono else 'NO'}")
    lines.extend(_gate_text("H3 overnight", gate))
    return lines, gate


def run_1d_decomposition(events: pd.DataFrame) -> tuple[pd.DataFrame, list[str], list[RegionGateResult]]:
    lines = ["=" * 50, "§6.5.2 1차원 조건부 분해 (전수)", "=" * 50]
    ev = assign_axis_bins(events)
    rows: list[dict] = []
    region_results: list[RegionGateResult] = []

    for axis in AXIS_ORDER:
        order = axis_bin_order(axis)
        lines.append(f"\n--- {axis} ---")
        bin_summaries = []
        for b in order:
            sub = ev.loc[ev[axis] == b]
            if len(sub) == 0:
                continue
            s = summarize_bin(sub, axis, b, RETURN_COL)
            bin_summaries.append(s)
            rows.append(
                {
                    "axis": s.axis,
                    "bin": s.bin_label,
                    "n_events": s.n_events,
                    "n_days": s.n_days,
                    "gross_mean_bp": s.gross_mean_bp,
                    "t_stat": s.t_stat,
                    "p_value": s.p_value,
                    "year_sign_match": s.year_sign_match,
                    "y2020_contrib_pct": s.y2020_contrib_pct,
                    "tail_bottom1pct_mean_bp": s.tail_bottom1pct_mean_bp,
                }
            )
            lines.append(
                f"  {b}: n={s.n_events:,}, days={s.n_days}, gross={s.gross_mean_bp:.1f}bp, "
                f"t={s.t_stat:.2f}, yrs+={s.year_sign_match}/4"
            )

        regions = find_1d_continuous_regions(bin_summaries, order, GROSS_MIN_BP)
        for region_bins in regions:
            mask = ev[axis].isin(region_bins)
            sub = ev.loc[mask]
            rg = evaluate_region_gate(sub, axis, region_bins, RETURN_COL, REALISTIC_COST)
            region_results.append(rg)
            lines.extend(_region_text(rg))

    return pd.DataFrame(rows), lines, region_results


def _2d_neighbors(i: int, j: int, ni: int, nj: int) -> list[tuple[int, int]]:
    out = []
    for di, dj in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
        ni_, nj_ = i + di, j + dj
        if 0 <= ni_ < ni and 0 <= nj_ < nj:
            out.append((ni_, nj_))
    return out


def _find_2d_components(
    grid: np.ndarray,
    order_a: list[str],
    order_b: list[str],
) -> list[list[tuple[str, str]]]:
    ni, nj = len(order_a), len(order_b)
    visited = np.zeros((ni, nj), dtype=bool)
    components: list[list[tuple[str, str]]] = []
    for i in range(ni):
        for j in range(nj):
            if visited[i, j] or not grid[i, j]:
                continue
            comp: list[tuple[str, str]] = []
            q: deque[tuple[int, int]] = deque([(i, j)])
            visited[i, j] = True
            while q:
                ci, cj = q.popleft()
                comp.append((order_a[ci], order_b[cj]))
                for ni_, nj_ in _2d_neighbors(ci, cj, ni, nj):
                    if not visited[ni_, nj_] and grid[ni_, nj_]:
                        visited[ni_, nj_] = True
                        q.append((ni_, nj_))
            components.append(comp)
    return components


def run_2d_cross(
    events: pd.DataFrame,
    summaries_1d: pd.DataFrame,
) -> tuple[pd.DataFrame, list[str], list[RegionGateResult]]:
    lines = ["=" * 50, "§6.5.2 2차원 교차 (유망 축 2개)", "=" * 50]
    ev = assign_axis_bins(events)
    top_axes = rank_axes_for_2d(summaries_1d)
    if len(top_axes) < 2:
        lines.append("유망 축 2개 미달 — 2D 교차 생략")
        return pd.DataFrame(), lines, []

    axis_a, axis_b = top_axes[0], top_axes[1]
    lines.append(f"선정 축: {axis_a} × {axis_b} (1D max gross_mean_bp 기준)")

    order_a = axis_bin_order(axis_a)
    order_b = axis_bin_order(axis_b)
    rows: list[dict] = []
    region_results: list[RegionGateResult] = []
    qualifying = np.zeros((len(order_a), len(order_b)), dtype=bool)

    for i, a in enumerate(order_a):
        for j, b in enumerate(order_b):
            sub = ev.loc[(ev[axis_a] == a) & (ev[axis_b] == b)]
            if len(sub) == 0:
                continue
            s = summarize_bin(sub, f"{axis_a}x{axis_b}", f"{a}|{b}", RETURN_COL)
            rows.append(
                {
                    "axis_a": axis_a,
                    "bin_a": a,
                    "axis_b": axis_b,
                    "bin_b": b,
                    "n_events": s.n_events,
                    "n_days": s.n_days,
                    "gross_mean_bp": s.gross_mean_bp,
                    "t_stat": s.t_stat,
                    "p_value": s.p_value,
                    "year_sign_match": s.year_sign_match,
                    "y2020_contrib_pct": s.y2020_contrib_pct,
                    "tail_bottom1pct_mean_bp": s.tail_bottom1pct_mean_bp,
                }
            )
            lines.append(
                f"  {a} × {b}: n={s.n_events:,}, gross={s.gross_mean_bp:.1f}bp, t={s.t_stat:.2f}"
            )
            if s.gross_mean_bp >= GROSS_MIN_BP and s.gross_mean_bp > 0:
                qualifying[i, j] = True

    components = _find_2d_components(qualifying, order_a, order_b)
    for comp in components:
        mask = pd.Series(False, index=ev.index)
        for a, b in comp:
            mask |= (ev[axis_a] == a) & (ev[axis_b] == b)
        sub = ev.loc[mask]
        label_bins = [f"{a}×{b}" for a, b in comp]
        rg = evaluate_region_gate(
            sub,
            f"{axis_a}x{axis_b}",
            label_bins,
            RETURN_COL,
            REALISTIC_COST,
        )
        region_results.append(rg)
        lines.extend(_region_text(rg))

    return pd.DataFrame(rows), lines, region_results


def prepare_events(panel: pd.DataFrame) -> pd.DataFrame:
    if "fwd_overnight" not in panel.columns:
        panel = add_forward_returns(panel)
    if "signal_day_return" not in panel.columns:
        panel = add_signal_day_return(panel)
    if "kospi_regime" not in panel.columns:
        regime = build_kospi_regime(panel)
        panel = panel.merge(regime, on="date", how="left")
    events = z2_events_overnight(panel)
    events = add_ignition_groups(events)
    return events


def main() -> int:
    t0 = time.perf_counter()
    PHASE2B_REPORT_DIR.mkdir(parents=True, exist_ok=True)

    print("[0/4] Sanity checks...")
    errors = run_phase2_sanity_checks()
    if errors:
        for e in errors:
            print(f"  FAIL: {e}")
        return 1
    print("  OK")

    print("[1/4] Load panel + events...")
    panel = load_insample_panel()
    panel = add_forward_returns(panel)
    panel = add_signal_day_return(panel)
    regime = build_kospi_regime(panel)
    panel = panel.merge(regime, on="date", how="left")
    events = prepare_events(panel)
    print(f"  z2 overnight events: {len(events):,}")

    print("[2/4] §6.5.1 H1/H3 overnight recheck...")
    all_lines = [
        "Phase 2b 조건부 오버나잇 알파 이벤트 스터디",
        f"인샘플: {panel['date'].min()} ~ {panel['date'].max()}",
        f"결과 변수: {RETURN_COL}",
        f"비용 허들: gross ≥ {GROSS_MIN_BP}bp (현실 {REALISTIC_COST*100:.2f}% / 보수 {CONSERVATIVE_COST*100:.2f}%)",
        f"z2 이벤트: {len(events):,}",
        "",
    ]

    h1_lines, h1_gate = run_h1_overnight(events)
    h3_lines, h3_gate = run_h3_overnight(panel)

    print("[3/4] §6.5.2 1D + 2D decomposition...")
    summaries_1d, decomp_lines, regions_1d = run_1d_decomposition(events)
    grid_2d, cross_lines, regions_2d = run_2d_cross(events, summaries_1d)
    all_regions = regions_1d + regions_2d
    passed_regions = [r for r in all_regions if r.passed]

    print("[4/4] Write reports...")
    all_lines.extend(h1_lines)
    all_lines.append("")
    all_lines.extend(h3_lines)
    all_lines.append("")
    all_lines.extend(decomp_lines)
    all_lines.append("")
    all_lines.extend(cross_lines)
    all_lines.extend(
        [
            "",
            "=" * 50,
            "§6.5.5 Phase 2b 종합 판정",
            "=" * 50,
            f"검토한 연속 영역 수: {len(all_regions)}",
            f"게이트 통과 영역 수: {len(passed_regions)}",
        ]
    )

    if passed_regions:
        all_lines.append("\n통과 영역 (Phase 3' 진행 가능):")
        for r in passed_regions:
            all_lines.append(
                f"  - {r.description}: gross={r.gross_mean_bp:.1f}bp, net={r.net_mean_bp:.1f}bp"
            )
        verdict = "PASS"
        proceed = True
    else:
        all_lines.append("\n통과 영역 없음 → 프로젝트 최종 종료")
        if all_regions:
            all_lines.append("\n최근접 후보 (참고, 미통과):")
            best = max(all_regions, key=lambda r: r.gross_mean_bp)
            all_lines.extend(_region_text(best))
        verdict = "FAIL"
        proceed = False

    all_lines.append(f"\nH1 overnight 그룹 게이트: {'통과' if h1_gate.passed else '기각'}")
    all_lines.append(f"H3 overnight 그룹 게이트: {'통과' if h3_gate.passed else '기각'}")
    all_lines.append("(H1/H3 그룹 게이트는 §6.5.5 생존 판정과 별개 — 조건 필터 후보 참고용)")

    report_path = PHASE2B_REPORT_DIR / "phase2b_event_study.txt"
    summary_path = PHASE2B_REPORT_DIR / "phase2b_gate_summary.txt"
    grid_1d_path = PHASE2B_REPORT_DIR / "phase2b_1d_grid.csv"
    grid_2d_path = PHASE2B_REPORT_DIR / "phase2b_2d_grid.csv"
    regions_path = PHASE2B_REPORT_DIR / "phase2b_regions.csv"

    text = "\n".join(all_lines)
    report_path.write_text(text, encoding="utf-8")
    summaries_1d.to_csv(grid_1d_path, index=False)
    if not grid_2d.empty:
        grid_2d.to_csv(grid_2d_path, index=False)
    else:
        grid_2d_path.write_text("axis_a,bin_a,axis_b,bin_b\n", encoding="utf-8")

    region_rows = [
        {
            "description": r.description,
            "axis": r.axis,
            "bins": "|".join(r.bins),
            "passed": r.passed,
            "n_events": r.n_events,
            "n_days": r.n_days,
            "gross_mean_bp": r.gross_mean_bp,
            "net_mean_bp": r.net_mean_bp,
            "t_stat": r.t_stat,
            "year_sign_match": r.year_sign_match,
            "y2020_contrib_pct": r.y2020_contrib_pct,
            "tail_bottom1pct_mean_bp": r.tail_bottom1pct_mean_bp,
            "failures": "; ".join(r.failures),
        }
        for r in all_regions
    ]
    pd.DataFrame(region_rows).to_csv(regions_path, index=False)

    summary = "\n".join(
        [
            f"verdict={verdict}",
            f"proceed_phase3={proceed}",
            f"n_passed_regions={len(passed_regions)}",
            f"h1_overnight_gate={h1_gate.passed}",
            f"h3_overnight_gate={h3_gate.passed}",
        ]
    )
    summary_path.write_text(summary, encoding="utf-8")

    elapsed = time.perf_counter() - t0
    print(f"Done in {elapsed:.1f}s")
    print(f"  {report_path}")
    print(f"  verdict: {verdict}")
    tail = text[-4000:] if len(text) > 4000 else text
    try:
        print("\n" + tail)
    except UnicodeEncodeError:
        print("\n" + tail.encode("ascii", errors="replace").decode("ascii"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
