# LA-MOM / OR-REV 백테스트 (00_archive)

> **세션 인수인계**: 새 채팅에서는 [`HANDOFF.md`](./HANDOFF.md)를 먼저 읽을 것.  
> (백테스트 결과 + Opening Drive 모의 전략 정리 포함)

한국 주식 **일봉** 기반 단기 전략 2종을 `c:\cursor\00_archive` 데이터로 백테스트하고,  
`02_maxV2`와 같은 형식의 **PPT 결과보고서**를 생성한다.

## 전략

| 키 | 이름 | 요약 |
|----|------|------|
| `la_mom` | **LA-MOM** (본선) | T일 유동성 가중 모멘텀 상위 ≤10종 → **T+1 시가 매수 → T+2 시가 매도** |
| `or_rev` | **OR-REV** (대안) | T일 급락+대금폭발 과매도 상위 ≤10종 → 동일 체결 |

공통: 시작 뱅크롤 **1억**, 매일 **÷10 슬롯**, 복리, 비용 **왕복 1%**, 롱만, 공시/뉴스 미사용.

## 데이터

- OHLCV: `c:\cursor\00_archive\data\naver_daily_archive\merged\{symbol}.json`
- sidecar: `...\features\{symbol}.parquet` (`trading_value`, `market_cap`, `market` …)
- 종목명: `c:\cursor\00_archive\data\kr_symbol_master.json` (ETF·우선주 필터)

참고: [00_archive README](../../00_archive/README.md), 기존 엔진 패턴은 `repair_v13_archive.py` / `02_maxV2/BACKTEST_PPT_HANDOFF.md`.

## 설치

```powershell
cd c:\cursor\04_fable5
pip install -r backtest_lamom\requirements.txt
$env:PYTHONIOENCODING='utf-8'
```

## 실행

```powershell
cd c:\cursor\04_fable5

# 1) 샘플 스모크
python -m backtest_lamom.sample_check

# 2) 기본 백테스트 (LA-MOM + OR-REV) + 비교 PPT
python -m backtest_lamom.run_baseline

# 3) 민감도 스윕
python -m backtest_lamom.run_sensitivity --list
python -m backtest_lamom.run_sensitivity --preset filter_sweep
python -m backtest_lamom.run_sensitivity --preset r1_cap_sweep
python -m backtest_lamom.run_sensitivity --preset or_rev_sweep
python -m backtest_lamom.run_sensitivity --preset strategy_compare
```

### CLI 주요 옵션

| 옵션 | 설명 |
|------|------|
| `--start` / `--end` | 기간 (기본 2020-01-01 ~ 2026-05-31) |
| `--min-mcap` | 시총 하한 (원) |
| `--min-trading-value` | 거래대금 하한 (원) |
| `--rv-min` / `--tvr-min` | LA-MOM 상대거래량·대금백분위 |
| `--no-ppt` | PPT 생략 |
| `--output-dir` | CSV/JSON 출력 폴더 |

## 출력

- CSV/JSON: `backtest_lamom/output/`
- PPT: 바탕화면 (없으면 `output/`)
  - `lamom_orrev_baseline_compare.pptx`
  - `lamom_filter_sweep.pptx` 등

## 매수·매도 (기본)

**LA-MOM 매수**  
전일(T) 기준 ETF·우선주 제외, 상장 60일+, 시총≥1,000억, 거래대금≥50억, 주가≥1,000원,  
`0 < R1 ≤ 15%`, `RV≥2`, `TVR≥0.7` 통과 종목 중 스코어 상위 ≤10종을 **T+1 시가** 매수.

**매도**  
**T+2 시가** 전량 청산.

**OR-REV 매수**  
동일 유니버스에서 `-25% ≤ R1 ≤ -12%`, `RV≥2`, `TVR≥0.6` 후 스코어 상위 ≤10종, **T+1 시가** 매수 → **T+2 시가** 매도.

## 민감도 PRESET 추가

`run_sensitivity.py` 의 `PRESETS` dict에 세트를 추가한다.  
`over` 에는 `StrategyParams` 필드만 넣으면 된다.
