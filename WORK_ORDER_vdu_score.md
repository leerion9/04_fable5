# 작업 지시서 — 응축→점화 스코어 병행 전략 (VDU Score)

- 발주: GO PD
- 작성일: 2026-07-12
- 대상: `c:\cursor\02_maxV2` (기존 `main.py` 병행 페이퍼 전략 추가)
- 기존 K 페이스 게이트(×3.0)와 **독립 뱅크롤·원장**으로 동시 운용

---

## 0. 한 줄 정의

전일까지 **응축(거래량 고갈·변동성 수축·이평 수렴·매집 흔적)** 스코어 ≥ 70인 종목만 후보로 두고,  
장중 **K=0.7 돌파 + pace_ratio ≥ 2.0**이면 페이퍼 매수. 청산은 **익일 시가**(K 돌파와 동일).

---

## 1. 장전 스코어 (총 100, 컷 70)

| 코드 | 점수 | 정의 |
|---|---|---|
| VDU | +25 | `vol_ma5/vol_ma20 ≤ 0.50` 이고 최근 5일 중 1일 이상 volume = 20일 최저 |
| ATR_SQ | +20 | `ATR14/close` 가 최근 60일(또는 가용일) 하위 20% |
| MA_CONV | +15 | `(max(MA5,20,60)-min(...))/close ≤ 0.03` |
| PP | +15 | Pocket Pivot: 상승일 거래량 > 직전 10거래일 하락일 최대 거래량, close ≥ MA10 |
| OBV_DIV | +15 | 20일 가격 횡보(±5%) 또는 저점 갱신인데 OBV가 20일 고점 근처(≥95%ile) 또는 OBV 고점 돌파 |
| MFI_TURN | +10 | 최근 5일 내 MFI14 ≤20 이탈 후, 전일 MFI > 그전일 MFI + 5 |

- 후보: total ≥ 70, 상한 **30종** (VDU+ATR_SQ 합 → 시총/유니버스 순서)
- 일봉은 **전일까지**만 사용 (룩어헤드 금지)
- open 없으면 상승일 ≈ `close > prev_close`

---

## 2. 장중 진입

- 돌파: 시가 + 전일(고−저)×**0.7** (k_range와 동일)
- pace ≥ **2.0** (기존 K는 3.0)
- 09:10~15:20, 추격 ≤1.02, 상한가 근접 금지
- 후보 풀 밖 종목은 이 전략에서 무시

---

## 3. 청산·자금

- 익일 시가 청산 + 당일 종가 비교 기록 (PaperLedger 동일 스키마)
- `PAPER_CAPITAL` 독립, 최대 5종

---

## 4. 로그

| 파일 | 내용 |
|---|---|
| `logs/paper_ledger_vdu_score.csv` | 페이퍼 원장 (K와 동일 스키마) |
| `logs/vdu_score_YYYYMMDD.csv` | 장전 점수 전수 |
| `logs/gate_YYYYMMDD.csv` | strategy=`vdu_score` 행으로 장중 판정 |

---

## 5. ENV

```
ENABLE_VDU_SCORE=true
VDU_SCORE_MIN=70
VDU_PACE_THRESHOLD=2.0
VDU_MAX_CANDIDATES=30
VDU_MAX_POSITIONS=5
```

파라미터 미세조정은 버전을 남겨 기록. 일봉 사후 그리드 탐색 금지.
