"""Aboitiz 세부·보홀 데이터 허브 — GitHub Pages 빌드.

claude.ai Data 유형 아티팩트의 로컬 백업(../artifacts/data-hub)을 읽어 정적 사이트를 만든다.

  python -I site/scripts/build.py          # 빌드 + 검사
  python -I site/scripts/build.py --check  # 검사만 (빌드 결과를 건드리지 않음)

만드는 것 (site/ 아래):
  index.html          페이지 (아티팩트 화면 + dash 대체 스크립트 연결)
  data/<이름>.json     데이터셋 7개 원본
  data/<이름>.csv      같은 데이터의 CSV (엑셀용 UTF-8 BOM)

직접 고치는 파일: site/assets/dash-shim.js, site/assets/tokens.css, 이 스크립트.
index.html 과 data/ 는 이 스크립트로만 다시 만든다.
"""
from __future__ import annotations

import csv
import html
import io
import json
import re
import sys
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent
PROJECT = SITE.parent
SRC = PROJECT / "artifacts" / "data-hub"
OUT_DATA = SITE / "data"

D3_URL = "https://cdnjs.cloudflare.com/ajax/libs/d3/7.9.0/d3.min.js"
FONTS_URL = ("https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;500;600"
             "&family=Noto+Serif+KR:wght@400;600&display=swap")

# 공개 사이트에 나오면 안 되는 것: 메일 주소 형식 전부(특정 주소를 여기 적으면 그 자체가 공개되므로), 트리거 ID·Claude 호출
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
FORBIDDEN = ["trig_", "claude.use(", "fire_trigger", "Claude Code Remote"]

# 이니셜 표기 정리 (공개 사본에서만)
TEXT_FIXES = [("EJ가 제공한", "제공받은"), ("EJ 제공 문서 정리", "제공 문서 정리"), ("EJ 제공", "제공")]


def fix_text(s: str) -> str:
    for a, b in TEXT_FIXES:
        s = s.replace(a, b)
    return s


def load_datasets() -> list[dict]:
    """db/datasets/*.json 메타를 읽고, source.url(/_blob/<id>)로 assets/<id>.json 원본을 찾는다."""
    out = []
    for meta_path in sorted((SRC / "db" / "datasets").glob("*.json")):
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        url = meta["source"]["url"]
        m = re.fullmatch(r"/_blob/([0-9a-f]{32})", url)
        if not m:
            raise SystemExit(f"알 수 없는 source.url: {meta_path.name} {url}")
        rows = json.loads((SRC / "assets" / f"{m.group(1)}.json").read_text(encoding="utf-8"))
        rows = json.loads(fix_text(json.dumps(rows, ensure_ascii=False)))
        out.append({
            "id": meta_path.stem,
            "title": meta.get("title", meta_path.stem),
            "description": fix_text(meta.get("description", "")),
            "updated": (meta.get("updated") or {}).get("at", "")[:10],
            "rows": rows,
        })
    fill_timeline_codes(out)
    return out


def fill_timeline_codes(datasets: list[dict]) -> None:
    """schedule_timeline 에는 dest_code 가 없는데 화면은 dest_code 로 묶어 그린다(원본 아티팩트에서도 빈 카드였음).
    flights 의 목적지 이름→코드 대응으로 채운다."""
    by_id = {d["id"]: d for d in datasets}
    if "schedule_timeline" not in by_id or "flights" not in by_id:
        return
    code_of = {f["dest"]: f["dest_code"] for f in by_id["flights"]["rows"] if f.get("dest") and f.get("dest_code")}
    for r in by_id["schedule_timeline"]["rows"]:
        if not r.get("dest_code"):
            if r.get("dest") not in code_of:
                raise SystemExit(f"schedule_timeline 목적지 코드를 찾지 못함: {r.get('dest')}")
            r["dest_code"] = code_of[r["dest"]]


def to_csv(rows: list[dict]) -> str:
    cols: list[str] = []
    for r in rows:
        for k in r:
            if k not in cols:
                cols.append(k)
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in cols})
    return "﻿" + buf.getvalue()


def sub_once(pattern: str, repl, text: str, what: str) -> str:
    new, n = re.subn(pattern, repl, text, count=1, flags=re.S)
    if n != 1:
        raise SystemExit(f"페이지 변환 실패: '{what}' 위치를 찾지 못함 (아티팩트 화면이 바뀌었는지 확인)")
    return new


def transform_page(page: str, datasets: list[dict]) -> str:
    page = fix_text(page)

    # 1) 업데이트 버튼(claude.ai 트리거 호출) 제거 — 현재 주간 스케줄 표시만 남김
    def keep_meta(m: re.Match) -> str:
        meta = re.search(r'<span class="ab-upd-meta">.*?조회</span>', m.group(0), flags=re.S)
        if not meta:
            raise SystemExit("페이지 변환 실패: ab-upd-meta")
        return f'<div class="ab-upd">\n      {meta.group(0)}\n    </div>'

    page = sub_once(r'<div class="ab-upd" id="upd-bar">.*?</div>\s*</div>\s*</div>', keep_meta, page, "upd-bar")
    page = sub_once(r"const TRIGGER_ID = .*?(?=function draw\(\) \{)", "", page, "업데이트 버튼 스크립트")

    # 2) '활용 방법' 카드: 채팅·Sources 안내를 정적 사이트 안내 + 데이터 내려받기로 바꿈
    items = "\n".join(
        f'          <li><span title="{html.escape(d["description"])}">{html.escape(d["title"])}'
        f' <span class="ab-dl-m">· {len(d["rows"])}행{(" · " + d["updated"]) if d["updated"] else ""}</span></span>'
        f'<span><a href="data/{d["id"]}.csv" download>CSV</a><a href="data/{d["id"]}.json">JSON</a></span></li>'
        for d in datasets
    )
    how = f'''<div class="ab-card" id="how-to-use">
        <h3>활용 방법</h3>
        <p class="ab-note">세부 막탄·보홀 팡라오 공항 한국 시장 진단에 쓰는 데이터를 한곳에 모은 페이지입니다.</p>
        <ol class="ab-steps">
          <li><span class="ab-strong">보기</span> — 위 탭에서 차트·표를 확인합니다. 숫자 위에 마우스를 올리면 세부 내용이 보입니다.</li>
          <li><span class="ab-strong">공유</span> — 탭을 연 상태의 주소(예: <code>#week</code>)를 그대로 보내면 그 탭이 열립니다.</li>
          <li><span class="ab-strong">내려받기</span> — 아래에서 원 데이터를 CSV(엑셀) 또는 JSON으로 받을 수 있습니다.</li>
        </ol>
        <ul class="ab-dl">
{items}
        </ul>
      </div>'''
    page = sub_once(r'<div class="ab-card" id="how-to-use">.*?</ol>\s*</div>', lambda m: how, page, "활용 방법 카드")
    return page


def build_html(page: str, datasets: list[dict]) -> str:
    sources = json.dumps([d["id"] for d in datasets])
    week = next((d for d in datasets if d["id"] == "week_meta"), None)
    basis = ""
    if week and week["rows"]:
        w = week["rows"][0]
        basis = f'주간 스케줄 {html.escape(str(w.get("label", "")))} · {html.escape(str(w.get("queried", "")))} 조회'
    return f'''<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Aboitiz 세부·보홀 데이터 허브</title>
<meta name="description" content="세부 막탄·보홀 팡라오 공항 한국 시장 진단용 항공 공급·스케줄·좌석 데이터 허브">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="{FONTS_URL}">
<link rel="stylesheet" href="assets/tokens.css">
<script src="{D3_URL}"></script>
<script>window.DASH_SOURCES = {sources};</script>
<script src="assets/dash-shim.js"></script>
</head>
<body>
<div id="dash-root">
{page}
<footer class="site-foot">
  <span>AVIAREPS Korea</span>
  <span>{basis}</span>
</footer>
</div>
</body>
</html>
'''


def check(index_html: str, data_files: dict[str, str]) -> list[str]:
    problems = []
    for name, text in [("index.html", index_html), *data_files.items()]:
        for bad in FORBIDDEN:
            if bad in text:
                problems.append(f"{name}: 금지 문자열 '{bad}'")
        for m in EMAIL_RE.findall(text):
            problems.append(f"{name}: 메일 주소 형식 '{m}'")
    return problems


def main() -> None:
    check_only = "--check" in sys.argv
    datasets = load_datasets()
    page = json.loads((SRC / "db" / "files" / "index.html.json").read_text(encoding="utf-8"))["text"]
    index_html = build_html(transform_page(page, datasets), datasets)

    data_files: dict[str, str] = {}
    for d in datasets:
        data_files[f"data/{d['id']}.json"] = json.dumps(d["rows"], ensure_ascii=False, indent=1) + "\n"
        data_files[f"data/{d['id']}.csv"] = to_csv(d["rows"])

    # 직접 고치는 파일도 검사
    assets = {f"assets/{p.name}": p.read_text(encoding="utf-8") for p in (SITE / "assets").glob("*")}
    problems = check(index_html, {**data_files, **assets})
    if problems:
        print("검사 실패:")
        for p in problems:
            print(" -", p)
        raise SystemExit(1)

    if check_only:
        print(f"검사 통과 (데이터셋 {len(datasets)}개, 파일 {len(data_files) + 1}개) — 쓰지 않음")
        return

    OUT_DATA.mkdir(exist_ok=True)
    (SITE / "index.html").write_text(index_html, encoding="utf-8", newline="\n")
    for rel, text in data_files.items():
        (SITE / rel).write_text(text, encoding="utf-8", newline="\n")
    print(f"빌드 완료: index.html + data/ {len(data_files)}개 파일 (데이터셋 {len(datasets)}개), 금지 문자열 0건")
    for d in datasets:
        print(f"  {d['id']:<18} {len(d['rows']):>4}행  {d['title']}")


if __name__ == "__main__":
    main()
