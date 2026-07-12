"""LA-MOM / OR-REV 백테스트 엔진 — 00_archive merged+features.

전략
----
1) LA-MOM (본선)
   - T일 종가 확정 후 유동성 가중 모멘텀 상위 N종 선정
   - T+1 시가 매수 → T+2 시가 청산 (오버나잇 1박)
2) OR-REV (대안)
   - T일 급락+거래대금 폭발 후 과매도 반등 후보 상위 N종
   - T+1 시가 매수 → T+2 시가 청산

공통
----
- 시작 뱅크롤 1억, 매일 슬롯=뱅크롤/10, 최대 10종 동등분할, 복리
- 비용 왕복 1% (매수·매도 각각 0.5% 반영)
- 공매도 없음, 공시/뉴스 미사용
- 일별 랭킹 상위 N (랜덤 샘플 아님)
"""

from __future__ import annotations

import argparse
import json
import math
import re
from dataclasses import asdict, dataclass, fields, replace
from math import floor
from pathlib import Path
from typing import Any, Callable, Iterable

import numpy as np
import pandas as pd
from tqdm import tqdm

# ---------------------------------------------------------------------------
# 경로 / 상수
# ---------------------------------------------------------------------------
ARCHIVE_BASE = Path(r"c:\cursor\00_archive\data\naver_daily_archive")
SYMBOL_MASTER = Path(r"c:\cursor\00_archive\data\kr_symbol_master.json")
MCAP_EDGE_SKIP = {"301410", "422260", "461270", "550043"}

INITIAL_BANKROLL = 100_000_000.0
MAX_DAILY_POSITIONS = 10
BUDGET_FIXED = 10_000_000.0
COST_TOTAL = 0.01  # 왕복 1%
BUY_COST = COST_TOTAL / 2.0
SELL_COST = COST_TOTAL / 2.0
WARMUP_DAYS = 40
RANDOM_SEED = 42  # 동점 처리용 (랭킹 자체는 점수순)

ETF_NAME_RE = re.compile(
    r"(KODEX|TIGER|ACE|RISE|KOSEF|HANARO|TIMEFOLIO|SOL |ARIRANG|KBSTAR|"
    r"TREX|FOCUS|WOORI |PLUS |UNICORN|ETF|ETN|인버스|레버리지)",
    re.IGNORECASE,
)
PREF_NAME_RE = re.compile(r"(우선|우B|우C|우$|2우|3우)")


# ---------------------------------------------------------------------------
# 파라미터
# ---------------------------------------------------------------------------
@dataclass
class StrategyParams:
    strategy: str = "la_mom"  # la_mom | or_rev
    start: str = "2020-01-01"
    end: str = "2026-05-31"
    archive_base: str = str(ARCHIVE_BASE)
    symbol_master: str = str(SYMBOL_MASTER)

    initial_bankroll: float = INITIAL_BANKROLL
    max_positions: int = MAX_DAILY_POSITIONS
    cost_total: float = COST_TOTAL
    budget_fixed: float = BUDGET_FIXED

    # 유니버스 필터
    exclude_etf: bool = True
    exclude_preferred: bool = True
    min_listing_days: int = 60
    min_mcap: float = 100_000_000_000.0  # 1,000억
    min_trading_value: float = 5_000_000_000.0  # 50억
    min_price: float = 1_000.0

    # LA-MOM
    rv_min: float = 2.0
    tvr_min: float = 0.7
    r1_max: float = 0.15
    r1_min: float = 0.0
    vol_ma_window: int = 20
    w_r1: float = 0.45
    w_r5: float = 0.25
    w_rv: float = 0.20
    w_tvr: float = 0.10

    # OR-REV
    rev_r1_min: float = -0.12  # T일 수익률 상한(더 음수여야 함) → R1 <= -12%
    rev_r1_floor: float = -0.25  # 너무 깊은 급락 제외
    rev_rv_min: float = 2.0
    rev_tvr_min: float = 0.6
    rev_w_r1: float = 0.40  # |R1| 가중 (낙폭 클수록)
    rev_w_rv: float = 0.30
    rev_w_tvr: float = 0.20
    rev_w_r5: float = 0.10  # 5일 과매도(음수) 가점

    # 체결 구조 (신호일=T, 종가 확정 후)
    # t1o_t2o: T+1 시가 매수 → T+2 시가 매도 (기본, 1박)
    # t1o_t1c: T+1 시가 매수 → T+1 종가 매도 (당일 청산)
    # tc_t1o : T 종가 매수 → T+1 시가 매도 (갭)
    # t1o_t2c: T+1 시가 매수 → T+2 종가 매도
    trade_mode: str = "t1o_t2o"

    seed: int = RANDOM_SEED
    verbose: bool = True


TRADE_MODE_LABELS = {
    "t1o_t2o": "T+1시가→T+2시가",
    "t1o_t1c": "T+1시가→T+1종가",
    "tc_t1o": "T종가→T+1시가",
    "t1o_t2c": "T+1시가→T+2종가",
}


def params_to_dict(p: StrategyParams) -> dict[str, Any]:
    d = asdict(p)
    d["buy_cost"] = p.cost_total / 2.0
    d["sell_cost"] = p.cost_total / 2.0
    d["cost_mult_legacy"] = 1.0 - p.cost_total  # PPT 호환
    return d


def override_params(base: StrategyParams, over: dict[str, Any]) -> StrategyParams:
    valid = {f.name for f in fields(StrategyParams)}
    clean = {k: v for k, v in over.items() if k in valid}
    return replace(base, **clean)


# ---------------------------------------------------------------------------
# 심볼 메타 / 로드
# ---------------------------------------------------------------------------
def load_symbol_names(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    symbols = payload.get("symbols") or {}
    return {str(k): str(v) for k, v in symbols.items()}


def is_etf_name(name: str) -> bool:
    return bool(ETF_NAME_RE.search(name or ""))


def is_preferred_name(name: str) -> bool:
    return bool(PREF_NAME_RE.search(name or ""))


def list_symbols(merged_dir: Path) -> list[str]:
    return sorted(p.stem for p in merged_dir.glob("*.json"))


def load_symbol_frame(
    symbol: str,
    merged_dir: Path,
    features_dir: Path,
    load_from: pd.Timestamp,
    end_ts: pd.Timestamp,
) -> pd.DataFrame | None:
    merged_path = merged_dir / f"{symbol}.json"
    feat_path = features_dir / f"{symbol}.parquet"
    if not merged_path.exists() or not feat_path.exists():
        return None

    payload = json.loads(merged_path.read_text(encoding="utf-8"))
    bars = payload.get("bars") or []
    if not bars:
        return None

    ohlcv = pd.DataFrame(bars)
    ohlcv = ohlcv.rename(
        columns={
            "date": "Date",
            "open": "Open",
            "high": "High",
            "low": "Low",
            "close": "Close",
            "volume": "Volume",
        }
    )
    ohlcv["Date"] = pd.to_datetime(ohlcv["Date"], format="%Y%m%d")
    for c in ("Open", "High", "Low", "Close", "Volume"):
        ohlcv[c] = pd.to_numeric(ohlcv[c], errors="coerce")

    feat = pd.read_parquet(feat_path)
    if feat.index.name == "date":
        feat = feat.reset_index()
    feat["Date"] = pd.to_datetime(feat["date"].astype(str), format="%Y%m%d")
    feat = feat.drop(columns=["date"], errors="ignore")

    df = ohlcv.merge(feat, on="Date", how="inner")
    df = df[(df["Date"] >= load_from) & (df["Date"] <= end_ts)]
    if len(df) < 25:
        return None

    if "trading_value" in df.columns:
        df["Value"] = pd.to_numeric(df["trading_value"], errors="coerce")
    else:
        df["Value"] = df["Close"] * df["Volume"]
    if "market_cap" in df.columns:
        df["MarketCap"] = pd.to_numeric(df["market_cap"], errors="coerce")
    else:
        return None

    df["market"] = df["market"].astype(str) if "market" in df.columns else ""
    df["symbol"] = symbol
    df = df.sort_values("Date").reset_index(drop=True)
    df["listing_days"] = np.arange(1, len(df) + 1)
    return df


def load_frames(params: StrategyParams) -> dict[str, pd.DataFrame]:
    archive = Path(params.archive_base)
    merged_dir = archive / "merged"
    features_dir = archive / "features"
    start_ts = pd.Timestamp(params.start)
    end_ts = pd.Timestamp(params.end)
    load_from = start_ts - pd.Timedelta(days=WARMUP_DAYS + 40)

    names = load_symbol_names(Path(params.symbol_master))
    symbols = list_symbols(merged_dir)
    frames: dict[str, pd.DataFrame] = {}

    it: Iterable[str] = symbols
    if params.verbose:
        it = tqdm(symbols, desc="load frames")

    for sym in it:
        if sym in MCAP_EDGE_SKIP:
            continue
        name = names.get(sym, "")
        if params.exclude_preferred and is_preferred_name(name):
            continue
        if params.exclude_etf and is_etf_name(name):
            continue

        df = load_symbol_frame(sym, merged_dir, features_dir, load_from, end_ts)
        if df is None or df.empty:
            continue
        if params.exclude_etf and "market" in df.columns:
            mvals = set(df["market"].dropna().astype(str).unique())
            if any("etf" in m.lower() for m in mvals):
                continue
        df["name"] = name
        frames[sym] = df

    if params.verbose:
        print(f"로드 완료: {len(frames)}종")
    return frames


# ---------------------------------------------------------------------------
# 패널 / 신호
# ---------------------------------------------------------------------------
def _zscore(s: pd.Series) -> pd.Series:
    mu = s.mean()
    sd = s.std(ddof=0)
    if sd is None or sd == 0 or np.isnan(sd):
        return pd.Series(0.0, index=s.index)
    return (s - mu) / sd


def build_panel(frames: dict[str, pd.DataFrame], params: StrategyParams) -> pd.DataFrame:
    """종목별 파생지표를 붙인 롱 패널."""
    rows: list[pd.DataFrame] = []
    w = params.vol_ma_window
    for sym, df in frames.items():
        x = df.copy()
        x["R1"] = x["Close"] / x["Close"].shift(1) - 1.0
        x["R5"] = x["Close"] / x["Close"].shift(5) - 1.0
        vol_ma = x["Volume"].shift(1).rolling(w, min_periods=max(5, w // 2)).mean()
        x["RV"] = x["Volume"] / vol_ma
        x["next_open"] = x["Open"].shift(-1)
        x["next_close"] = x["Close"].shift(-1)
        x["next2_open"] = x["Open"].shift(-2)
        x["next2_close"] = x["Close"].shift(-2)
        rows.append(x)

    panel = pd.concat(rows, ignore_index=True)
    # 횡단면 거래대금 백분위 (당일)
    panel["TVR"] = panel.groupby("Date")["Value"].rank(pct=True, method="average")
    return panel


def _fill_prices_for_mode(day: pd.DataFrame, params: StrategyParams) -> pd.Series:
    """trade_mode별 매수/매도 가능 여부 마스크."""
    mode = params.trade_mode
    base = (
        day["MarketCap"].notna()
        & (day["MarketCap"] >= params.min_mcap)
        & day["Value"].notna()
        & (day["Value"] >= params.min_trading_value)
        & day["Close"].notna()
        & (day["Close"] >= params.min_price)
        & (day["listing_days"] >= params.min_listing_days)
    )
    if mode == "t1o_t2o":
        return (
            base
            & day["next_open"].notna()
            & (day["next_open"] > 0)
            & day["next2_open"].notna()
            & (day["next2_open"] > 0)
        )
    if mode == "t1o_t1c":
        return (
            base
            & day["next_open"].notna()
            & (day["next_open"] > 0)
            & day["next_close"].notna()
            & (day["next_close"] > 0)
        )
    if mode == "tc_t1o":
        return (
            base
            & (day["Close"] > 0)
            & day["next_open"].notna()
            & (day["next_open"] > 0)
        )
    if mode == "t1o_t2c":
        return (
            base
            & day["next_open"].notna()
            & (day["next_open"] > 0)
            & day["next2_close"].notna()
            & (day["next2_close"] > 0)
        )
    raise ValueError(f"unknown trade_mode: {mode}")


def _universe_mask(day: pd.DataFrame, params: StrategyParams) -> pd.Series:
    return _fill_prices_for_mode(day, params)


def _prices_from_row(row: Any, mode: str) -> tuple[float, float]:
    if mode == "t1o_t2o":
        return float(row.next_open), float(row.next2_open)
    if mode == "t1o_t1c":
        return float(row.next_open), float(row.next_close)
    if mode == "tc_t1o":
        return float(row.Close), float(row.next_open)
    if mode == "t1o_t2c":
        return float(row.next_open), float(row.next2_close)
    raise ValueError(f"unknown trade_mode: {mode}")


def select_la_mom(day: pd.DataFrame, params: StrategyParams) -> pd.DataFrame:
    u = day.loc[_universe_mask(day, params)].copy()
    if u.empty:
        return u
    ok = (
        (u["R1"] > params.r1_min)
        & (u["R1"] <= params.r1_max)
        & (u["RV"] >= params.rv_min)
        & (u["TVR"] >= params.tvr_min)
        & u["R5"].notna()
        & u["RV"].notna()
    )
    u = u.loc[ok].copy()
    if u.empty:
        return u

    z_r1 = _zscore(u["R1"])
    z_r5 = _zscore(u["R5"])
    z_rv = _zscore(np.log(u["RV"].clip(lower=1e-6)))
    z_tvr = _zscore(u["TVR"])
    u["score"] = (
        params.w_r1 * z_r1
        + params.w_r5 * z_r5
        + params.w_rv * z_rv
        + params.w_tvr * z_tvr
    )
    return u.sort_values(["score", "Value"], ascending=[False, False]).head(params.max_positions)


def select_or_rev(day: pd.DataFrame, params: StrategyParams) -> pd.DataFrame:
    u = day.loc[_universe_mask(day, params)].copy()
    if u.empty:
        return u
    ok = (
        (u["R1"] <= params.rev_r1_min)
        & (u["R1"] >= params.rev_r1_floor)
        & (u["RV"] >= params.rev_rv_min)
        & (u["TVR"] >= params.rev_tvr_min)
        & u["R5"].notna()
        & u["RV"].notna()
    )
    u = u.loc[ok].copy()
    if u.empty:
        return u

    # 낙폭·유동성 클수록 가점 (R1은 음수 → -R1)
    z_drop = _zscore(-u["R1"])
    z_rv = _zscore(np.log(u["RV"].clip(lower=1e-6)))
    z_tvr = _zscore(u["TVR"])
    z_r5 = _zscore(-u["R5"].clip(upper=0))  # 5일도 약세일수록
    u["score"] = (
        params.rev_w_r1 * z_drop
        + params.rev_w_rv * z_rv
        + params.rev_w_tvr * z_tvr
        + params.rev_w_r5 * z_r5
    )
    return u.sort_values(["score", "Value"], ascending=[False, False]).head(params.max_positions)


SELECTOR: dict[str, Callable[[pd.DataFrame, StrategyParams], pd.DataFrame]] = {
    "la_mom": select_la_mom,
    "or_rev": select_or_rev,
}


def generate_signals(panel: pd.DataFrame, params: StrategyParams) -> list[dict]:
    start_ts = pd.Timestamp(params.start)
    end_ts = pd.Timestamp(params.end)
    # 신호일 T: next2_open 결측이면 유니버스 마스크에서 탈락
    mask = (panel["Date"] >= start_ts) & (panel["Date"] <= end_ts)
    sub = panel.loc[mask]
    selector = SELECTOR[params.strategy]
    signals: list[dict] = []

    grouped = sub.groupby("Date", sort=True)
    it = grouped
    if params.verbose:
        it = tqdm(grouped, desc=f"signals[{params.strategy}]", total=grouped.ngroups)

    for d, day in it:
        picks = selector(day, params)
        if picks.empty:
            continue
        signal_date = pd.Timestamp(d).strftime("%Y-%m-%d")
        mode = params.trade_mode
        for row in picks.itertuples(index=False):
            buy_px, sell_px = _prices_from_row(row, mode)
            if buy_px <= 0 or sell_px <= 0 or math.isnan(buy_px) or math.isnan(sell_px):
                continue
            signals.append(
                {
                    "signal_date": signal_date,
                    "date": signal_date,
                    "entry_date": None,
                    "ticker": str(row.symbol),
                    "score": float(row.score),
                    "buy_price": buy_px,
                    "sell_price": sell_px,
                    "next_open": buy_px,
                    "target": buy_px,
                    "trade_mode": mode,
                    "R1": float(row.R1) if pd.notna(row.R1) else None,
                    "R5": float(row.R5) if pd.notna(row.R5) else None,
                    "RV": float(row.RV) if pd.notna(row.RV) else None,
                    "TVR": float(row.TVR) if pd.notna(row.TVR) else None,
                    "market_cap": float(row.MarketCap) if pd.notna(row.MarketCap) else None,
                    "value": float(row.Value) if pd.notna(row.Value) else None,
                }
            )
    return signals


def _resolve_entry_exit(
    signal_date: str,
    day_index: dict[str, int],
    trading_days: list[pd.Timestamp],
    mode: str,
) -> tuple[str, str] | None:
    """신호일 → (entry_date, exit_date)."""
    if signal_date not in day_index:
        return None
    i = day_index[signal_date]
    if mode == "t1o_t2o":
        if i + 2 >= len(trading_days):
            return None
        return (
            trading_days[i + 1].strftime("%Y-%m-%d"),
            trading_days[i + 2].strftime("%Y-%m-%d"),
        )
    if mode == "t1o_t1c":
        if i + 1 >= len(trading_days):
            return None
        e = trading_days[i + 1].strftime("%Y-%m-%d")
        return e, e
    if mode == "tc_t1o":
        if i + 1 >= len(trading_days):
            return None
        return (
            trading_days[i].strftime("%Y-%m-%d"),
            trading_days[i + 1].strftime("%Y-%m-%d"),
        )
    if mode == "t1o_t2c":
        if i + 2 >= len(trading_days):
            return None
        return (
            trading_days[i + 1].strftime("%Y-%m-%d"),
            trading_days[i + 2].strftime("%Y-%m-%d"),
        )
    raise ValueError(f"unknown trade_mode: {mode}")

# ---------------------------------------------------------------------------
# 체결 / 뱅크롤
# ---------------------------------------------------------------------------
def _apply_buy_cost(price: float, cost_total: float) -> float:
    return price * (1.0 + cost_total / 2.0)


def _apply_sell_cost(price: float, cost_total: float) -> float:
    return price * (1.0 - cost_total / 2.0)


def signals_to_fixed_trades(signals: list[dict], params: StrategyParams) -> list[dict]:
    trades: list[dict] = []
    for sig in signals:
        buy_px = _apply_buy_cost(float(sig["buy_price"]), params.cost_total)
        sell_px = _apply_sell_cost(float(sig["sell_price"]), params.cost_total)
        shares = int(floor(params.budget_fixed / buy_px))
        if shares < 1:
            continue
        buy_amt = shares * buy_px
        sell_amt = shares * sell_px
        trades.append(
            {
                **sig,
                "shares": shares,
                "buy_amt": round(buy_amt, 0),
                "sell_amt": round(sell_amt, 0),
                "pnl": round(sell_amt - buy_amt, 0),
                "ret": sell_amt / buy_amt - 1.0,
            }
        )
    return trades


def _trading_calendar(panel: pd.DataFrame, start: str, end: str) -> list[pd.Timestamp]:
    start_ts = pd.Timestamp(start)
    end_ts = pd.Timestamp(end)
    days = sorted({pd.Timestamp(d) for d in panel["Date"].unique() if start_ts <= pd.Timestamp(d) <= end_ts})
    return days


def _record_trade(pos: dict, sell_amt: float, exit_date: str) -> dict:
    return {
        "signal_date": pos["signal_date"],
        "date": pos["entry_date"],
        "entry_date": pos["entry_date"],
        "exit_date": exit_date,
        "ticker": pos["ticker"],
        "score": pos.get("score"),
        "target": pos["buy_price"],
        "next_open": pos["buy_price"],
        "buy_price": pos["buy_price"],
        "sell_price": pos["sell_price"],
        "trade_mode": pos.get("trade_mode"),
        "shares": pos["shares"],
        "buy_amt": round(pos["buy_amt"], 0),
        "sell_amt": round(sell_amt, 0),
        "pnl": round(sell_amt - pos["buy_amt"], 0),
        "ret": sell_amt / pos["buy_amt"] - 1.0,
        "slot_budget": round(pos["slot_budget"], 0),
    }


def simulate_bankroll(
    signals: list[dict],
    trading_days: list[pd.Timestamp],
    params: StrategyParams,
) -> tuple[list[dict], list[dict], float]:
    """trade_mode에 따라 entry/exit 일자를 잡고 복리 시뮬.

    equity_curve: 오버나잇 청산 직후 · 신규 매수 전 현금 기준.
    당일 청산(t1o_t1c)은 매수 직후 같은 날 매도.
    """
    mode = params.trade_mode
    day_index = {d.strftime("%Y-%m-%d"): i for i, d in enumerate(trading_days)}
    by_entry: dict[str, list[dict]] = {}
    for sig in signals:
        resolved = _resolve_entry_exit(sig["signal_date"], day_index, trading_days, mode)
        if resolved is None:
            continue
        entry, exit_day = resolved
        item = dict(sig)
        item["entry_date"] = entry
        item["exit_date"] = exit_day
        item["trade_mode"] = mode
        by_entry.setdefault(entry, []).append(item)

    for entry, lst in by_entry.items():
        lst.sort(key=lambda x: (-float(x.get("score") or 0), -float(x.get("value") or 0)))
        by_entry[entry] = lst[: params.max_positions]

    bankroll = float(params.initial_bankroll)
    executed: list[dict] = []
    equity_curve: list[dict] = []
    pending_exit: dict[str, list[dict]] = {}

    for day in trading_days:
        day_str = day.strftime("%Y-%m-%d")

        # 1) 오버나잇 포지션 청산 (entry < exit)
        for pos in pending_exit.pop(day_str, []):
            sell_px = _apply_sell_cost(float(pos["sell_price"]), params.cost_total)
            sell_amt = pos["shares"] * sell_px
            bankroll += sell_amt
            executed.append(_record_trade(pos, sell_amt, day_str))

        # 2) 평가 (청산 후 · 매수 전)
        equity_curve.append({"date": day_str, "bankroll": round(bankroll, 0)})

        # 3) 당일 신규 매수
        day_sigs = by_entry.get(day_str, [])
        if not day_sigs:
            continue
        slot = bankroll / params.max_positions
        for sig in day_sigs:
            buy_px = _apply_buy_cost(float(sig["buy_price"]), params.cost_total)
            shares = int(floor(slot / buy_px))
            if shares < 1:
                continue
            buy_amt = shares * buy_px
            if buy_amt > bankroll:
                continue
            bankroll -= buy_amt
            pos = {
                **sig,
                "shares": shares,
                "buy_amt": buy_amt,
                "slot_budget": slot,
            }
            # 당일 청산 (시가→종가)
            if sig["entry_date"] == sig["exit_date"]:
                sell_px = _apply_sell_cost(float(sig["sell_price"]), params.cost_total)
                sell_amt = shares * sell_px
                bankroll += sell_amt
                executed.append(_record_trade(pos, sell_amt, sig["exit_date"]))
            else:
                pending_exit.setdefault(sig["exit_date"], []).append(pos)

    for day_str, positions in list(pending_exit.items()):
        for pos in positions:
            sell_px = _apply_sell_cost(float(pos["sell_price"]), params.cost_total)
            sell_amt = pos["shares"] * sell_px
            bankroll += sell_amt
            executed.append(_record_trade(pos, sell_amt, day_str))

    return executed, equity_curve, bankroll


def calc_mdd(equity_curve: list[dict]) -> float:
    if not equity_curve:
        return 0.0
    peak = float(equity_curve[0]["bankroll"])
    mdd = 0.0
    for row in equity_curve:
        br = float(row["bankroll"])
        peak = max(peak, br)
        if peak > 0:
            mdd = max(mdd, (peak - br) / peak)
    return mdd


def yearly_stats(
    executed: list[dict],
    equity_curve: list[dict],
    *,
    start_ts: pd.Timestamp,
    end_ts: pd.Timestamp,
    final_bankroll: float,
    initial_bankroll: float,
) -> list[dict]:
    eq = {pd.Timestamp(r["date"]): float(r["bankroll"]) for r in equity_curve}
    days_sorted = sorted(eq.keys())
    edf = pd.DataFrame(executed)
    rows: list[dict] = []
    for year in range(start_ts.year, end_ts.year + 1):
        if not edf.empty and "entry_date" in edf.columns:
            yt = edf[edf["entry_date"].astype(str).str.startswith(str(year))]
        elif not edf.empty:
            yt = edf[edf["date"].astype(str).str.startswith(str(year))]
        else:
            yt = edf
        n = len(yt)
        win_rate = (len(yt[yt["pnl"] > 0]) / n * 100) if n else 0.0

        if year == start_ts.year:
            start_br = float(initial_bankroll)
        else:
            first = next((d for d in days_sorted if d.year == year), None)
            start_br = eq[first] if first is not None else float(initial_bankroll)

        if year == end_ts.year:
            end_br = final_bankroll
        else:
            nxt = next((d for d in days_sorted if d.year == year + 1), None)
            end_br = eq[nxt] if nxt is not None else final_bankroll

        rows.append(
            {
                "year": year,
                "trades": n,
                "win_rate": win_rate,
                "return_pct": (end_br / start_br - 1.0) * 100 if start_br > 0 else 0.0,
                "start_bankroll": round(start_br, 0),
                "end_bankroll": round(end_br, 0),
            }
        )
    return rows


def assemble_results(
    fixed_df: pd.DataFrame,
    executed: list[dict],
    equity_curve: list[dict],
    final_bankroll: float,
    params: StrategyParams,
) -> dict:
    start_ts = pd.Timestamp(params.start)
    if equity_curve:
        effective_end = pd.Timestamp(equity_curve[-1]["date"])
    else:
        effective_end = pd.Timestamp(params.end)

    cum_ret = final_bankroll / params.initial_bankroll - 1.0
    years = max((effective_end - start_ts).days / 365.25, 1 / 365.25)
    cagr = (final_bankroll / params.initial_bankroll) ** (1 / years) - 1.0
    mdd = calc_mdd(equity_curve)
    yearly = yearly_stats(
        executed,
        equity_curve,
        start_ts=start_ts,
        end_ts=effective_end,
        final_bankroll=final_bankroll,
        initial_bankroll=params.initial_bankroll,
    )

    fixed_summary: dict = {}
    if fixed_df is not None and not fixed_df.empty:
        wins = fixed_df[fixed_df["pnl"] > 0]
        daily = fixed_df.groupby("date").size()
        fixed_summary = {
            "trades": int(len(fixed_df)),
            "trade_days": int(len(daily)),
            "net_pnl": float(fixed_df["pnl"].sum()),
            "profit": float(wins["pnl"].sum()),
            "profit_cnt": int(len(wins)),
            "loss": float(fixed_df["pnl"].sum() - wins["pnl"].sum()),
            "loss_cnt": int(len(fixed_df) - len(wins)),
            "win_rate": float(len(wins) / len(fixed_df) * 100),
            "avg_ret": float(fixed_df["ret"].mean() * 100),
            "avg_daily": float(daily.mean()),
        }

    edf = pd.DataFrame(executed)
    bank_summary: dict = {}
    if not edf.empty:
        bwins = edf[edf["pnl"] > 0]
        bdaily = edf.groupby("date").size()
        bank_summary = {
            "trades": int(len(edf)),
            "trade_days": int(len(bdaily)),
            "win_rate": float(len(bwins) / len(edf) * 100),
            "final_bankroll": float(final_bankroll),
            "cum_ret": float(cum_ret * 100),
            "cagr": float(cagr * 100),
            "mdd": float(mdd * 100),
        }

    p = params_to_dict(params)
    p["effective_end"] = effective_end.strftime("%Y-%m-%d")
    p["cost_mult"] = 1.0 - params.cost_total
    p["sell_mode"] = params.trade_mode
    p["trade_mode_label"] = TRADE_MODE_LABELS.get(params.trade_mode, params.trade_mode)
    p["K"] = None
    p["vol_spike_mult"] = params.rv_min
    p["mcap_top_ratio"] = None

    return {
        "params": p,
        "fixed": fixed_summary,
        "bankroll": bank_summary,
        "yearly": yearly,
        "equity_curve": equity_curve,
        "final_bankroll": float(final_bankroll),
        "executed": executed,
    }


def print_summary(res: dict, *, label: str = "") -> None:
    p = res["params"]
    fx = res.get("fixed") or {}
    bk = res.get("bankroll") or {}
    print("\n" + "=" * 56)
    print(f"결과 [{label or p.get('strategy')}] {p.get('start')} ~ {p.get('effective_end')}")
    print(f"전략={p.get('strategy')} · 모드={p.get('trade_mode_label', p.get('trade_mode'))} · 비용={p.get('cost_total')*100:.1f}% · 슬롯={p.get('max_positions')}")
    print("=" * 56)
    if fx:
        print(
            f"[고정 1천만] 매매 {fx['trades']:,}건 · 승률 {fx['win_rate']:.2f}% · "
            f"평균수익 {fx['avg_ret']:+.2f}% · 순손익 {fx['net_pnl']:+,.0f}"
        )
    if bk:
        print(
            f"[뱅크롤] 매매 {bk['trades']:,}건 · 승률 {bk['win_rate']:.2f}% · "
            f"최종 {bk['final_bankroll']:,.0f} · CAGR {bk['cagr']:+.2f}% · MDD {bk['mdd']:.2f}%"
        )
        print("--- 년도별 ---")
        for row in res.get("yearly") or []:
            print(
                f"  {row['year']}: {row['trades']:,}건 · 승률 {row['win_rate']:.1f}% · "
                f"수익 {row['return_pct']:+.1f}% · "
                f"{row['start_bankroll']:,.0f} → {row['end_bankroll']:,.0f}"
            )
    else:
        print("체결 없음")


# ---------------------------------------------------------------------------
# 실행
# ---------------------------------------------------------------------------
def run_backtest(
    params: StrategyParams,
    *,
    frames: dict[str, pd.DataFrame] | None = None,
    panel: pd.DataFrame | None = None,
    output_dir: Path | None = None,
) -> dict:
    if params.strategy not in SELECTOR:
        raise ValueError(f"unknown strategy: {params.strategy}")

    if frames is None:
        frames = load_frames(params)
    if not frames:
        if params.verbose:
            print("프레임 없음")
        return {}

    if panel is None:
        if params.verbose:
            print("패널 구축 중…")
        panel = build_panel(frames, params)

    signals = generate_signals(panel, params)
    if params.verbose:
        print(f"신호 {len(signals):,}건")

    fixed = signals_to_fixed_trades(signals, params)
    fixed_df = pd.DataFrame(fixed)
    trading_days = _trading_calendar(panel, params.start, params.end)
    executed, equity_curve, final_br = simulate_bankroll(signals, trading_days, params)
    res = assemble_results(fixed_df, executed, equity_curve, final_br, params)

    if output_dir is not None:
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        tag = params.strategy
        if not fixed_df.empty:
            fixed_df.to_csv(output_dir / f"{tag}_fixed_trades.csv", index=False, encoding="utf-8-sig")
        if executed:
            pd.DataFrame(executed).to_csv(
                output_dir / f"{tag}_bankroll_trades.csv", index=False, encoding="utf-8-sig"
            )
        pd.DataFrame(equity_curve).to_csv(
            output_dir / f"{tag}_equity.csv", index=False, encoding="utf-8-sig"
        )
        summary = {
            "params": res["params"],
            "fixed": res["fixed"],
            "bankroll": res["bankroll"],
            "yearly": res["yearly"],
        }
        (output_dir / f"{tag}_summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )

    if params.verbose:
        print_summary(res)
    return res


def run_both_baselines(
    *,
    start: str = "2020-01-01",
    end: str = "2026-05-31",
    output_dir: Path | None = None,
    verbose: bool = True,
    overrides: dict[str, Any] | None = None,
) -> dict[str, dict]:
    """LA-MOM + OR-REV 기본 백테스트 (프레임 1회 로드)."""
    base = StrategyParams(start=start, end=end, verbose=verbose)
    if overrides:
        base = override_params(base, overrides)

    frames = load_frames(base)
    panel = build_panel(frames, base)
    out: dict[str, dict] = {}
    for strat in ("la_mom", "or_rev"):
        p = replace(base, strategy=strat)
        out[strat] = run_backtest(p, frames=frames, panel=panel, output_dir=output_dir)
    return out


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="LA-MOM / OR-REV archive backtest")
    p.add_argument("--strategy", choices=["la_mom", "or_rev", "both"], default="both")
    p.add_argument("--start", default="2020-01-01")
    p.add_argument("--end", default="2026-05-31")
    p.add_argument("--archive-base", default=str(ARCHIVE_BASE))
    p.add_argument("--output-dir", default=str(Path(__file__).resolve().parent / "output"))
    p.add_argument("--min-mcap", type=float, default=100_000_000_000.0)
    p.add_argument("--min-trading-value", type=float, default=5_000_000_000.0)
    p.add_argument("--rv-min", type=float, default=2.0)
    p.add_argument("--tvr-min", type=float, default=0.7)
    p.add_argument("--r1-max", type=float, default=0.15)
    p.add_argument("--cost", type=float, default=1.0, help="왕복 비용 %%")
    p.add_argument("--quiet", action="store_true")
    return p.parse_args()


def main() -> None:
    args = _parse_args()
    over = {
        "archive_base": args.archive_base,
        "min_mcap": args.min_mcap,
        "min_trading_value": args.min_trading_value,
        "rv_min": args.rv_min,
        "tvr_min": args.tvr_min,
        "r1_max": args.r1_max,
        "cost_total": args.cost / 100.0,
        "verbose": not args.quiet,
    }
    out_dir = Path(args.output_dir)
    if args.strategy == "both":
        run_both_baselines(
            start=args.start, end=args.end, output_dir=out_dir, verbose=not args.quiet, overrides=over
        )
    else:
        p = override_params(
            StrategyParams(strategy=args.strategy, start=args.start, end=args.end),
            over,
        )
        run_backtest(p, output_dir=out_dir)


if __name__ == "__main__":
    main()
