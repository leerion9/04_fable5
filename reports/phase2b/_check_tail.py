"""Phase 2b 20%+ 구간 검증용 일회성 스크립트 (판정 재확인 목적, 전략 탐색 아님)."""
import pandas as pd

df = pd.read_parquet(r"data/panel_features.parquet")
df = df.sort_values(["symbol", "date"])
df["next_open"] = df.groupby("symbol", observed=True)["open"].shift(-1)

ins = df[(df["date"] <= 20231228) & (df["in_universe"]) & (df["turnover_z60"] >= 2)].copy()
ev = ins[ins["daily_return"] >= 0.20].copy()
ev["fwd_on"] = ev["next_open"] / ev["close"] - 1
ev = ev.dropna(subset=["fwd_on"])
ev["closed_at_high"] = ev["close"] >= ev["high"]
ev["near_limit"] = (ev["daily_return"] >= 0.29) | ev["closed_at_high"]

print("20%+ z2 events:", len(ev))
print("daily_return >= 29% (상한가 근접):", (ev["daily_return"] >= 0.29).sum())
print("close == high (상한가 마감 프록시):", ev["closed_at_high"].sum(),
      "({:.1f}%)".format(ev["closed_at_high"].mean() * 100))
print()
print("전체 평균 오버나잇(bp): {:.1f}".format(ev["fwd_on"].mean() * 1e4))
lu = ev[ev["near_limit"]]
nl = ev[~ev["near_limit"]]
print("상한가성(체결 불확실) 평균(bp): {:.1f}, n={}".format(lu["fwd_on"].mean() * 1e4, len(lu)))
print("상한가성 제외 평균(bp): {:.1f}, n={}".format(nl["fwd_on"].mean() * 1e4, len(nl)))
print()
n_tail = max(1, int(len(ev) * 0.01))
tail = ev.nsmallest(n_tail, "fwd_on")
print("하위 1% ({}건) 평균: {:.2f}%".format(n_tail, tail["fwd_on"].mean() * 100))
print()
w = ev.nsmallest(12, "fwd_on")[["date", "symbol", "daily_return", "fwd_on", "near_limit"]]
w["daily_return"] = (w["daily_return"] * 100).round(1)
w["fwd_on"] = (w["fwd_on"] * 100).round(1)
print("최악 오버나잇 12건:")
print(w.to_string(index=False))
