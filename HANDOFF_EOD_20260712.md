# 세션 인수인계 — 2026-07-12 장후 (EOD)

다음 채팅에서 **이 파일과 `TODO_NEXT.md`를 먼저** 읽을 것.  
(오전 인수인계 `HANDOFF_20260712.md`는 오전 스냅샷. **최신은 본 파일.**)

---

## 오늘 완료 요약

### 1. VDU 응축 스코어 병행 전략 (`c:\cursor\02_maxV2`)

- `ENABLE_VDU_SCORE` — K 돌파와 병행 페이퍼 (독립 뱅크롤)
- 장전: VDU/ATR수축/이평수렴/PP/OBV/MFI 점수 ≥70, 후보 최대 30
- 장중: K=0.7 + **pace ≥ 2.0** (기존 K 페이스는 3.0 유지)
- 청산: 익일 시가
- 명세: `c:\cursor\04_fable5\WORK_ORDER_vdu_score.md`
- 원장: `logs/paper_ledger_vdu_score.csv`
- 점수: `logs/vdu_score_YYYYMMDD.csv`
- 테스트: `pytest` 61 passed (당시)

### 2. `04_fable5` GitHub

- https://github.com/leerion9/04_fable5 (`main`)
- `data/`는 gitignore

### 3. DART 재무 이벤트 수집 (`c:\cursor\00_archive`) — D1·D2 완료

| 단계 | 상태 | 내용 |
|------|------|------|
| **D1** | ✅ | 스크립트 + 50종 스모크 |
| **D2** | ✅ | soft 35k까지 본수집 (약 2시간) |
| **D3** | 대기 | 쿼터 리셋 후 이어받기 |
| **D4** | 대기 | 본수집 마무리 |
| **D5** | 대기 | 일별 as-of + features 조인 |
| **D6** | 대기 | 정합 리포트 |

- 범위: 사업연도 **2020~2026** (일봉 창과 동일)
- 스크립트: `python -m scripts.archive_fundamentals_collect --year-from 2020 --year-to 2026`
- soft **35,000** / hard 40,000 — `master/dart_quota.json` (gitignore, 로컬만)
- 진행: `master/fundamentals_collect_progress.json`

**D2 종료 시점 수치 (2026-07-12 15:21 KST)**

| 항목 | 값 |
|------|-----|
| completed | **1,249종** |
| no_corp (우선주 등) | **96종** |
| 이벤트 합 | **29,726건** |
| quota | **35000/35000** (soft 도달, `073640`에서 중단) |
| 남은 대략 | ≈2,790종 → D3+D4 |

---

## 내일 할 일 (우선)

1. **D3** — 동일 명령으로 이어받기 (completed/no_corp 스킵됨). soft 리셋 확인 후 실행.
2. (여유 시) MaxV2 VDU 커밋/푸시 여부 확인
3. (후순위) 상장/폐장 메타 ↔ 백테스트

복붙 프롬프트:

```
c:\cursor\04_fable5\HANDOFF_EOD_20260712.md 와 TODO_NEXT.md 읽고,
00_archive DART 재무 D3 이어받아줘.
python -m scripts.archive_fundamentals_collect --year-from 2020 --year-to 2026
soft 35000 지키면서 완료 보고.
```

---

## 저장소 맵

| 경로 | 역할 |
|------|------|
| `04_fable5` | 문서·연구 명세·HANDOFF |
| `02_maxV2` | 페이퍼 봇 (K/전일고가/OD/테마/VDU) |
| `00_archive` | 일봉 아카이브 + DART 재무 수집 |
