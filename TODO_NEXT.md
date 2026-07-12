# 후속 작업 TODO (2026-07-12 EOD 갱신)

새 채팅: **`HANDOFF_EOD_20260712.md` + 본 파일** 먼저 읽을 것.

---

## 우선순위

| 순서 | 항목 | 상태 |
|------|------|------|
| 1 | **재무 D3** — DART 이벤트 이어받기 (soft 35k) | **내일 최우선** |
| 2 | 재무 D4~D6 — 본수집 완료 → as-of 조인 → 리포트 | 대기 |
| 3 | MaxV2 VDU 전략 — 페이퍼 운용 관찰 | ✅ 구현됨 (커밋/푸시 확인) |
| 4 | 상장/폐장 메타를 백테스트·리포트에 연결 | 대기 |
| 5 | 테마맵 페이퍼 | ✅ 운용 중 |

## 재무 수집 (D1~D6)

- 범위: **2020~2026** / 스크립트: `python -m scripts.archive_fundamentals_collect`
- 스키마: `00_archive/docs/FUNDAMENTALS_SCHEMA.md` §4
- **D1·D2 완료** (2026-07-12): completed **1,249** / no_corp **96** / soft **35000** 도달
- **D3**: 쿼터 리셋 후 같은 명령으로 이어받기
- `.env`의 `DART_API_KEY`는 커밋 금지

```powershell
cd c:\cursor\00_archive
python -m scripts.archive_fundamentals_collect --year-from 2020 --year-to 2026
```

## 1. 상장일·폐장일

**이미 있는 것 (`00_archive`)**
- `master/listing_events.json`, `core/listing_window.py`, 상폐 OHLCV

**할 일**
- [ ] 백테스트 로드 시 listing_events 필터
- [ ] 상폐·정지 청산 규칙 + 플래그
- [ ] 결과 CSV/PPT에 영향 건 분리

## 2. 테마맵 / VDU (MaxV2)

- 테마: `logs/paper_ledger_theme_map.csv`, `ENABLE_THEME_MAP`
- VDU: `logs/paper_ledger_vdu_score.csv`, `ENABLE_VDU_SCORE`
- 명세: `WORK_ORDER_vdu_score.md`
- 기동: `python main.py` (페이퍼 5전략 병행)

## 3. Git

| repo | remote |
|------|--------|
| `04_fable5` | https://github.com/leerion9/04_fable5 |
| `02_maxV2` | https://github.com/leerion9/maxV2 |
| `00_archive` | https://github.com/leerion9/00_archive |
