"""Phase 2 통계: 날짜 클러스터링 t-test, 게이트 판정."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.stats import mannwhitneyu, ttest_ind, ttest_rel

MIN_EVENTS = 500
MIN_DAYS = 100
MIN_TSTAT = 2.5
MIN_EFFECT_BP = 20
MIN_YEAR_SIGN_MATCH = 3
INSAMPLE_YEARS = (2020, 2021, 2022, 2023)


@dataclass
class GateResult:
    passed: bool
    n_events_a: int
    n_events_b: int
    n_days_a: int
    n_days_b: int
    t_stat: float
    p_value: float
    effect_bp: float
    year_signs: dict[int, float]
    year_sign_match: int
    failures: list[str]


def daily_series(events: pd.DataFrame, return_col: str) -> pd.Series:
    s = events.groupby("date")[return_col].mean()
    return s[np.isfinite(s)]


def clustered_welch_ttest(
    events_a: pd.DataFrame,
    events_b: pd.DataFrame,
    return_col: str = "fwd_swing",
) -> tuple[float, float, float]:
    """일별 평균 수익률 시계열 Welch t-test. effect = mean(A)-mean(B) in bp."""
    da = daily_series(events_a, return_col)
    db = daily_series(events_b, return_col)
    if len(da) < 2 or len(db) < 2:
        return float("nan"), float("nan"), float("nan")
    t, p = ttest_ind(da, db, equal_var=False)
    effect_bp = (da.mean() - db.mean()) * 10_000
    return float(t), float(p), float(effect_bp)


def year_effects(
    events_a: pd.DataFrame,
    events_b: pd.DataFrame,
    return_col: str = "fwd_swing",
) -> dict[int, float]:
    """연도별 이벤트 평균 수익률 차이 (A-B) bp."""
    out: dict[int, float] = {}
    events_a = events_a.copy()
    events_b = events_b.copy()
    events_a["year"] = events_a["date"].astype(str).str[:4].astype(int)
    events_b["year"] = events_b["date"].astype(str).str[:4].astype(int)
    for year in INSAMPLE_YEARS:
        a = events_a.loc[events_a["year"] == year, return_col]
        b = events_b.loc[events_b["year"] == year, return_col]
        a = a[np.isfinite(a)]
        b = b[np.isfinite(b)]
        if len(a) == 0 or len(b) == 0:
            out[year] = float("nan")
        else:
            out[year] = (a.mean() - b.mean()) * 10_000
    return out


def evaluate_gate(
    events_a: pd.DataFrame,
    events_b: pd.DataFrame,
    return_col: str = "fwd_swing",
    expect_a_gt_b: bool = True,
) -> GateResult:
    """§6.4 통과 게이트 판정."""
    failures: list[str] = []
    n_a = len(events_a)
    n_b = len(events_b)
    n_days_a = events_a["date"].nunique()
    n_days_b = events_b["date"].nunique()

    if n_a < MIN_EVENTS:
        failures.append(f"A 이벤트 {n_a} < {MIN_EVENTS}")
    if n_b < MIN_EVENTS:
        failures.append(f"B 이벤트 {n_b} < {MIN_EVENTS}")
    if n_days_a < MIN_DAYS:
        failures.append(f"A 발생일 {n_days_a} < {MIN_DAYS}")
    if n_days_b < MIN_DAYS:
        failures.append(f"B 발생일 {n_days_b} < {MIN_DAYS}")

    t_stat, p_value, effect_bp = clustered_welch_ttest(events_a, events_b, return_col)
    if np.isnan(t_stat) or abs(t_stat) < MIN_TSTAT:
        failures.append(f"|t-stat| {t_stat:.2f} < {MIN_TSTAT}")

    if expect_a_gt_b:
        if effect_bp < MIN_EFFECT_BP:
            failures.append(f"효과 {effect_bp:.1f}bp < {MIN_EFFECT_BP}bp (A>B 기대)")
    else:
        if effect_bp > -MIN_EFFECT_BP:
            failures.append(f"효과 {effect_bp:.1f}bp > -{MIN_EFFECT_BP}bp (B>A 기대)")

    year_signs = year_effects(events_a, events_b, return_col)
    valid_signs = [v for v in year_signs.values() if not np.isnan(v)]
    if expect_a_gt_b:
        year_sign_match = sum(1 for v in valid_signs if v > 0)
    else:
        year_sign_match = sum(1 for v in valid_signs if v < 0)
    if year_sign_match < MIN_YEAR_SIGN_MATCH:
        failures.append(f"연도 부호 일치 {year_sign_match}/{len(INSAMPLE_YEARS)} < {MIN_YEAR_SIGN_MATCH}")

    return GateResult(
        passed=len(failures) == 0,
        n_events_a=n_a,
        n_events_b=n_b,
        n_days_a=n_days_a,
        n_days_b=n_days_b,
        t_stat=t_stat,
        p_value=p_value,
        effect_bp=effect_bp,
        year_signs=year_signs,
        year_sign_match=year_sign_match,
        failures=failures,
    )


def paired_daily_ttest(events: pd.DataFrame, col_a: str, col_b: str) -> tuple[float, float]:
    """일별 평균 대응표본 t-test (H2)."""
    sub = events[[col_a, col_b, "date"]].copy()
    sub = sub[np.isfinite(sub[col_a]) & np.isfinite(sub[col_b])]
    daily_a = sub.groupby("date")[col_a].mean()
    daily_b = sub.groupby("date")[col_b].mean()
    aligned = pd.concat([daily_a, daily_b], axis=1, keys=["a", "b"]).dropna()
    if len(aligned) < 2:
        return float("nan"), float("nan")
    t, p = ttest_rel(aligned["a"], aligned["b"])
    return float(t), float(p)


def mann_whitney(events_a: pd.DataFrame, events_b: pd.DataFrame, return_col: str) -> tuple[float, float]:
    da = daily_series(events_a, return_col).values
    db = daily_series(events_b, return_col).values
    if len(da) == 0 or len(db) == 0:
        return float("nan"), float("nan")
    u, p = mannwhitneyu(da, db, alternative="two-sided")
    return float(u), float(p)


def monotonicity_check(bin_means: pd.Series) -> bool:
    """구간 평균이 단조증가하는지."""
    vals = bin_means.dropna().tolist()
    if len(vals) < 2:
        return False
    return all(vals[i] <= vals[i + 1] for i in range(len(vals) - 1))


# --- Phase 2b (§6.5.5) ---

PHASE2B_MIN_EVENTS = 500
PHASE2B_MIN_DAYS = 100
PHASE2B_MIN_TSTAT = 2.5
PHASE2B_GROSS_MIN_BP = 50
PHASE2B_TAIL_FLOOR = -0.10


@dataclass
class BinSummary:
    axis: str
    bin_label: str
    n_events: int
    n_days: int
    gross_mean_bp: float
    t_stat: float
    p_value: float
    year_means_bp: dict[int, float]
    year_sign_match: int
    y2020_contrib_pct: float
    tail_bottom1pct_mean_bp: float


@dataclass
class RegionGateResult:
    axis: str
    bins: list[str]
    n_events: int
    n_days: int
    gross_mean_bp: float
    net_mean_bp: float
    t_stat: float
    p_value: float
    year_means_bp: dict[int, float]
    year_sign_match: int
    y2020_contrib_pct: float
    tail_bottom1pct_mean_bp: float
    passed: bool
    failures: list[str]
    description: str


def clustered_one_sample_ttest(
    events: pd.DataFrame,
    return_col: str = "fwd_overnight",
) -> tuple[float, float, float]:
    """일별 평균 수익률 시계열 one-sample t-test (vs 0)."""
    daily = daily_series(events, return_col)
    if len(daily) < 2:
        return float("nan"), float("nan"), float("nan")
    t, p = ttest_ind(daily, np.zeros(len(daily)), equal_var=False)
    effect_bp = daily.mean() * 10_000
    return float(t), float(p), float(effect_bp)


def year_means_single(events: pd.DataFrame, return_col: str = "fwd_overnight") -> dict[int, float]:
    out: dict[int, float] = {}
    sub = events.copy()
    sub["year"] = sub["date"].astype(str).str[:4].astype(int)
    for year in INSAMPLE_YEARS:
        vals = sub.loc[sub["year"] == year, return_col]
        vals = vals[np.isfinite(vals)]
        out[year] = float(vals.mean() * 10_000) if len(vals) else float("nan")
    return out


def y2020_contribution_pct(events: pd.DataFrame, return_col: str = "fwd_overnight") -> float:
    """양(+) 연도 기여 중 2020 비중. 전체 합이 0 이하면 NaN."""
    sub = events.copy()
    sub["year"] = sub["date"].astype(str).str[:4].astype(int)
    contrib: dict[int, float] = {}
    for year in INSAMPLE_YEARS:
        vals = sub.loc[sub["year"] == year, return_col]
        vals = vals[np.isfinite(vals)]
        contrib[year] = float(vals.sum()) if len(vals) else 0.0
    pos_total = sum(v for v in contrib.values() if v > 0)
    if pos_total <= 0:
        return float("nan")
    return max(0.0, contrib.get(2020, 0.0)) / pos_total * 100


def tail_bottom1pct_mean(events: pd.DataFrame, return_col: str = "fwd_overnight") -> float:
    vals = events[return_col].dropna()
    if len(vals) == 0:
        return float("nan")
    k = max(1, int(np.ceil(len(vals) * 0.01)))
    return float(vals.nsmallest(k).mean())


def summarize_bin(
    events: pd.DataFrame,
    axis: str,
    bin_label: str,
    return_col: str = "fwd_overnight",
) -> BinSummary:
    t_stat, p_value, gross_bp = clustered_one_sample_ttest(events, return_col)
    year_bp = year_means_single(events, return_col)
    valid_years = [v for v in year_bp.values() if not np.isnan(v)]
    year_sign_match = sum(1 for v in valid_years if v > 0)
    return BinSummary(
        axis=axis,
        bin_label=bin_label,
        n_events=len(events),
        n_days=events["date"].nunique(),
        gross_mean_bp=gross_bp,
        t_stat=t_stat,
        p_value=p_value,
        year_means_bp=year_bp,
        year_sign_match=year_sign_match,
        y2020_contrib_pct=y2020_contribution_pct(events, return_col),
        tail_bottom1pct_mean_bp=tail_bottom1pct_mean(events, return_col) * 10_000,
    )


def evaluate_region_gate(
    events: pd.DataFrame,
    axis: str,
    bins: list[str],
    return_col: str = "fwd_overnight",
    realistic_cost: float = 0.0025,
) -> RegionGateResult:
    """§6.5.5 연속 영역 게이트."""
    failures: list[str] = []
    n_events = len(events)
    n_days = events["date"].nunique()
    t_stat, p_value, gross_bp = clustered_one_sample_ttest(events, return_col)
    net_bp = gross_bp - realistic_cost * 10_000
    year_bp = year_means_single(events, return_col)
    valid_years = [v for v in year_bp.values() if not np.isnan(v)]
    year_sign_match = sum(1 for v in valid_years if v > 0)
    y2020_pct = y2020_contribution_pct(events, return_col)
    tail_mean = tail_bottom1pct_mean(events, return_col)

    if gross_bp < PHASE2B_GROSS_MIN_BP:
        failures.append(f"gross {gross_bp:.1f}bp < {PHASE2B_GROSS_MIN_BP}bp")
    if n_events < PHASE2B_MIN_EVENTS:
        failures.append(f"events {n_events} < {PHASE2B_MIN_EVENTS}")
    if n_days < PHASE2B_MIN_DAYS:
        failures.append(f"days {n_days} < {PHASE2B_MIN_DAYS}")
    if np.isnan(t_stat) or t_stat < PHASE2B_MIN_TSTAT:
        failures.append(f"t-stat {t_stat:.2f} < {PHASE2B_MIN_TSTAT}")
    if year_sign_match < MIN_YEAR_SIGN_MATCH:
        failures.append(f"연도 부호 일치 {year_sign_match}/4 < {MIN_YEAR_SIGN_MATCH}")
    if not np.isnan(y2020_pct) and y2020_pct > 50:
        failures.append(f"2020 단독 기여 {y2020_pct:.1f}% > 50%")
    if not np.isnan(tail_mean) and tail_mean < PHASE2B_TAIL_FLOOR:
        failures.append(
            f"하위 1% 평균 {tail_mean*100:.2f}% < {PHASE2B_TAIL_FLOOR*100:.0f}%"
        )

    bin_str = "+".join(bins)
    desc = f"{axis}[{bin_str}]"
    return RegionGateResult(
        axis=axis,
        bins=bins,
        n_events=n_events,
        n_days=n_days,
        gross_mean_bp=gross_bp,
        net_mean_bp=net_bp,
        t_stat=t_stat,
        p_value=p_value,
        year_means_bp=year_bp,
        year_sign_match=year_sign_match,
        y2020_contrib_pct=y2020_pct,
        tail_bottom1pct_mean_bp=tail_mean * 10_000 if not np.isnan(tail_mean) else float("nan"),
        passed=len(failures) == 0,
        failures=failures,
        description=desc,
    )


def find_1d_continuous_regions(
    summaries: list[BinSummary],
    bin_order: list[str],
    min_gross_bp: float = PHASE2B_GROSS_MIN_BP,
) -> list[list[str]]:
    """같은 부호(+)이며 gross >= min_gross_bp인 최장 연속 구간들."""
    by_bin = {s.bin_label: s for s in summaries}
    regions: list[list[str]] = []
    current: list[str] = []
    for b in bin_order:
        s = by_bin.get(b)
        if s and s.gross_mean_bp >= min_gross_bp and s.gross_mean_bp > 0:
            current.append(b)
        else:
            if len(current) >= 1:
                regions.append(current)
            current = []
    if current:
        regions.append(current)
    return [r for r in regions if len(r) >= 1]


def rank_axes_for_2d(summaries_df: pd.DataFrame, min_events: int = 100) -> list[str]:
    """1D 결과에서 유망 축 2개 선정: bin gross_mean_bp 최대값 기준."""
    eligible = summaries_df.loc[summaries_df["n_events"] >= min_events]
    if eligible.empty:
        eligible = summaries_df
    scores = (
        eligible.groupby("axis")["gross_mean_bp"]
        .max()
        .sort_values(ascending=False)
    )
    return scores.index.tolist()[:2]

