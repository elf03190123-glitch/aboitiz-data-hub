# Aboitiz 세부·보홀 데이터 허브

세부 막탄(CEB)·보홀 팡라오(TAG) 공항 한국 시장 진단에 쓰는 항공 공급·주간 운항 스케줄·기종별 좌석 데이터를 모은 정적 페이지입니다.

- 페이지: https://elf03190123-glitch.github.io/aboitiz-data-hub/
- 데이터: `data/*.json`, `data/*.csv` (데이터셋 7개)
- 기준: 주간 운항 스케줄 2026-10-16~10-22(2026-10-16 조회), 원문 스케줄 2026-10-15

## 구조

| 경로 | 내용 |
|---|---|
| `index.html` | 페이지 (빌드 결과 — 직접 고치지 않음) |
| `data/` | 데이터셋 JSON·CSV (빌드 결과) |
| `assets/dash-shim.js` | 데이터 불러오기·집계 런타임 |
| `assets/tokens.css` | 색상·글꼴·여백 값 (라이트/다크) |
| `scripts/build.py` | 원본 백업에서 `index.html`·`data/`를 만드는 스크립트 |

AVIAREPS Korea
