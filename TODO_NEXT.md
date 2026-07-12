# 후속 작업 TODO (2026-07-12 갱신)

새 채팅: **`HANDOFF_20260712.md` + 본 파일** 먼저 읽을 것.

테마맵·재무 파이프라인은 커밋/푸시 완료. **재무 전량 수집은 다음 요청 시.**

---

## 우선순위

| 순서 | 항목 | 상태 |
|------|------|------|
| 1 | **테마맵** — MaxV2 페이퍼 병행 | ✅ 푸시 `maxV2@bf44f48` |
| 2 | 상장/폐장 메타를 백테스트·결과 리포트에 연결 | 대기 |
| 3 | 재무정보(as-of) 수집·패널 조인 | 파이프라인 ✅ `00_archive@79edb57` / **전량 수집 대기** |
| 4 | 거래량 사전탐지 — VDU 응축 스코어 병행 전략 | ✅ MaxV2 `ENABLE_VDU_SCORE` / `WORK_ORDER_vdu_score.md` |

## 다음 채팅 (재무 전량)

- 스키마: `00_archive/docs/FUNDAMENTALS_SCHEMA.md`
- 테스트 재실행: `python -m scripts.archive_fundamentals_test --symbol 005930 --years 2023 2024`
- 쿼터: hard 40k / soft 35k → `master/dart_quota.json`
- `.env`의 `DART_API_KEY`는 **커밋하지 않음** (로컬만)

## 1. 상장일·폐장일 (확인 결론 → 남은 일)

**이미 있는 것 (`00_archive`)**
- `master/listing_events.json` (4,137종, listing/delisting + 상폐 190종 events)
- `core/listing_window.py` (tradable window)
- 상폐 종목 OHLCV 수집 완료

**아직 없는 것**
- `04_fable5` / `backtest_lamom` 엔진이 `listing_events` 미사용
- 백테스트 결과에서 상장·상폐 영향 건 **별도 고지** 없음

**할 일**
- [ ] 백테스트 로드 시 listing_events로 거래 가능 구간 필터
- [ ] 보유 중 상폐·정지 시 청산 규칙 + 플래그
- [ ] 결과 CSV/PPT에 `listing_event` / `delist_impact` 건수·목록 분리 출력

## 2. 테마맵

- 원장: `c:\cursor\02_maxV2\logs\paper_ledger_theme_map.csv`
- 맵: `c:\cursor\02_maxV2\config\theme_map.csv`
- 갱신: `python -m scripts.update_theme_map` (금 장후)
- 운용: `python main.py` (`ENABLE_THEME_MAP=true`)

## 3. 재무 (다음 작업)

- 이벤트 + 일별 as-of sidecar (merged OHLCV 불변)
- DART 1차, CFS 우선, as-of=`rcept_dt`
- 전량 수집 시 soft 35k/일 chunk

## 4. 거래량 사전탐지

- ✅ VDU 응축 스코어 병행 전략 구현 (`02_maxV2`, `ENABLE_VDU_SCORE`)
- 명세: `WORK_ORDER_vdu_score.md`
- 원장: `c:\cursor\02_maxV2\logs\paper_ledger_vdu_score.csv`
- 장전 점수: `logs/vdu_score_YYYYMMDD.csv` (장 시작 `prepare_universe` 시 전수 갱신)
