# -*- coding: utf-8 -*-
"""사람이 좌표를 적은 장소 표(CSV)를 analysis/tour-places.csv에 새 장소로 추가한다(인증키 · 네트워크 없이).

    python -m tools.add_manual_places                       # 후보 판정만 찍는다(파일은 바꾸지 않는다)
    python -m tools.add_manual_places --apply               # 새 장소를 tour-places.csv 끝에 붙이고 place_signgu.json에 시군구 코드를 넣는다
    python -m tools.add_manual_places --csv <표.csv> --apply

입력 표(기본 analysis/citytour_manual_places.csv, 앱 yuramit-frontend scripts/data/citytour-manual-places.csv와 같은 파일)의 열:
    region(지역) · stopName(시티투어 노선 표기) · tours(노선 수) · ko · en · cat · lat · lng · signgu(법정동 시군구 코드) · muni(시군구 이름) · desc · descEn\n    · nearOk(1이면 기존 장소 250m 안이어도 다른 곳으로 보고 넣는다. 사람이 확인한 이웃 장소)\n    · coord(좌표 근거. 비면 「좌표 수기 입력(지도 검증 필요, 날짜)」, 지오코딩한 표는 「카카오 로컬 좌표 …」)\n    · source(출처 앞 문구. 비면 「시티투어 경유지(n개 노선, 노선 표기 「…」)」. 연관 관광지 표 analysis/related_manual_places.csv는 「한국관광공사 연관 관광지(… 언급)」)

규칙은 앱 yuramit-frontend scripts/add-manual-places.mjs와 같다(두 저장소의 장소 표가 같게 늘어난다). 0번만 앱보다 먼저 들어갔다.
  0. 이미 있는 장소는 저장된 id를 쓴다. id는 처음 넣을 때 한 번만 계산하고, 그 뒤에는 다시 계산한 값으로 새 장소를 만들지 않는다.
     - 표의 지역 · 이름으로 계산한 id가 장소 표에 있으면 그 장소다(기존(id)).
     - 장소 표에 같은 지역 · 같은 이름의 장소가 있으면 그 장소의 저장된 id를 쓴다(기존(이름)). place_fixes로 도시 · 이름을 고친 장소
       (대전 → 금산 · 영동 · 옥천 6곳, 「안동시 외」 → 「안동 안기동 석조여래좌상」)는 다시 계산한 id가 저장된 id와 다르다.
     - 계산한 id가 합쳐서 사라진 id(analysis/place_aliases.csv의 drop)면 남긴 장소(keep)다(기존(별칭)). 사라진 id를 되살리지 않는다.
     - 위치 대조(2번)는 장소 표의 지금 좌표와 함께, 이미 있는 장소로 판정된 행이 표에 적어 둔 좌표로도 한다.
       place_fixes로 좌표를 옮긴 장소 옆의 행(같은 절터의 다른 보물 등)이 처음 넣을 때처럼 그 장소로 판정된다.
  1. 새 장소의 id는 ctm<sha1("지역|이름") 앞 8자리>다.
  2. 기존 장소와 250m 안이거나, 1km 안에서 이름 글자쌍이 절반 넘게 겹치면(add_popular_places.match_by_location) 이미 있는 장소다.
  3. 권역은 그 지역 행에 가장 많은 값(없으면 전국), 추천 체류는 범주의 기존 중앙값(없으면 60), English는 표의 en,
     출처는 「시티투어 경유지(n개 노선, 노선 표기 「…」) · 좌표 수기 입력(지도 검증 필요, 날짜)」. 좌표는 관광정보가 아니라 사람이 적은 값이니
     뒤에 tools/verify_coords.py로 관광정보 좌표와 대조하는 것이 좋다.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import re
import sys
from pathlib import Path

from tools.clean_place_sources import clean_source
from tools.merge_same_places import ALIASES_CSV, read_aliases
from tools.add_popular_places import (
    COLUMNS,
    PLACES_CSV,
    SIGNGU_JSON,
    append_rows,
    match_by_location,
    read_places,
    read_signgu,
    region_macro,
    stay_medians,
    write_signgu,
)

ROOT = Path(__file__).resolve().parents[1]
MANUAL_CSV = ROOT / "analysis" / "citytour_manual_places.csv"
DATE = "2026-10-03"
ID_PREFIX = "ctm"


def manual_id(region: str, ko: str) -> str:
    """앱 scripts/add-manual-places.mjs manualId와 같다"""
    return ID_PREFIX + hashlib.sha1(f"{region}|{ko}".encode("utf-8")).hexdigest()[:8]


def read_manual(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def alias_target(pid: str, aliases: dict[str, str]) -> str:
    """합쳐서 사라진 id → 끝까지 따라간 남긴 id(연쇄 a → b → c, 순환이면 멈춘다)"""
    seen = {pid}
    while pid in aliases and aliases[pid] not in seen:
        pid = aliases[pid]
        seen.add(pid)
    return pid


def stored_id(region: str, ko: str, ids: set[str], by_name: dict[tuple[str, str], str], aliases: dict[str, str]) -> tuple[str, str] | None:
    """이미 있는 장소면 (판정, 저장된 id). id를 다시 계산해 새 장소를 만들지 않는다"""
    pid = manual_id(region, ko)
    if pid in ids:
        return "기존(id)", pid
    if (region, ko) in by_name:
        return "기존(이름)", by_name[(region, ko)]
    if pid in aliases:
        return "기존(별칭)", alias_target(pid, aliases)
    return None


def manual_rows(rows: list[dict], places: list[dict], date: str = DATE, aliases: dict[str, str] | None = None) -> tuple[list[dict], list[dict]]:
    """표 행 → (새 장소 행, 판정표). 기존 장소와 겹치는 행은 판정표에만 남는다(순수 함수).
    aliases는 합쳐서 사라진 id → 남긴 id(analysis/place_aliases.csv)."""
    aliases = aliases or {}
    stays = stay_medians(places)
    ids = {p["id"] for p in places}
    by_name: dict[tuple[str, str], str] = {}
    for p in places:
        by_name.setdefault((p["지역"].strip(), p["이름(한국어)"].strip()), p["id"])
    names = {p["id"]: p["이름(한국어)"] for p in places}
    pool = list(places)
    # 이미 있는 장소로 판정되는 행이 표에 적어 둔 좌표(처음 넣을 때의 좌표). place_fixes로 옮긴 장소 옆의 행도 그 장소로 본다
    for r in rows:
        region, ko = (r.get("region") or "").strip(), (r.get("ko") or "").strip()
        if not region or not ko:
            continue
        try:
            lat, lng = float(r["lat"]), float(r["lng"])
        except (KeyError, TypeError, ValueError):
            continue
        found = stored_id(region, ko, ids, by_name, aliases)
        if found:
            pool.append({"id": found[1], "이름(한국어)": ko, "위도": str(lat), "경도": str(lng)})
    new_rows: list[dict] = []
    verdicts: list[dict] = []
    for r in rows:
        region = (r.get("region") or "").strip()
        ko = (r.get("ko") or "").strip()
        verdict = {"지역": region, "노선 표기": (r.get("stopName") or "").strip(), "이름": ko, "판정": "", "장소 id": "", "장소 이름": ""}
        try:
            lat, lng = float(r["lat"]), float(r["lng"])
        except (KeyError, TypeError, ValueError):
            verdict["판정"] = "빈 이름 · 지역 · 좌표"
            verdicts.append(verdict)
            continue
        if not region or not ko:
            verdict["판정"] = "빈 이름 · 지역 · 좌표"
            verdicts.append(verdict)
            continue
        found = stored_id(region, ko, ids, by_name, aliases)
        if found:
            verdict.update(판정=found[0], **{"장소 id": found[1], "장소 이름": names.get(found[1], "")})
            verdicts.append(verdict)
            continue
        pid = manual_id(region, ko)
        near = None if (r.get("nearOk") or "").strip() == "1" else match_by_location(ko, lat, lng, pool)
        if near:
            verdict.update(판정="기존(위치)", **{"장소 id": near["id"], "장소 이름": names.get(near["id"], near["이름(한국어)"])})
            verdicts.append(verdict)
            continue
        cat = (r.get("cat") or "heal").strip()
        tours = int(r.get("tours") or 1)
        stop = verdict["노선 표기"] or ko
        new = {c: "" for c in COLUMNS}
        new.update({
            "id": pid, "권역": region_macro(places, region), "지역": region,
            "이름(한국어)": ko, "English": (r.get("en") or "").strip() or ko,
            "카테고리": cat, "위도": f"{lat:.5f}", "경도": f"{lng:.5f}",
            "추천 체류(분)": str(stays.get(cat, 60)),
            # 출처 칸에는 작업 기록(날짜 · 사용자 요청 · 검증 메모)을 남기지 않는다(tools/clean_place_sources.py)
            "출처": clean_source(f"{(r.get('source') or '').strip() or f'시티투어 경유지({tours}개 노선, 노선 표기 「{stop}」)'} · {(r.get('coord') or '').strip() or f'좌표 수기 입력(지도 검증 필요, {date})'}"),
            "설명": (r.get("desc") or "").strip() or f"{region} 시티투어 경유지({tours}개 노선)",
        })
        new_rows.append(new)
        pool.append(new)
        ids.add(pid)
        by_name.setdefault((region, ko), pid)
        names[pid] = ko
        verdict.update(판정="신규", **{"장소 id": pid, "장소 이름": ko})
        verdicts.append(verdict)
    return new_rows, verdicts


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", type=Path, default=MANUAL_CSV, help="사람이 좌표를 적은 장소 표")
    ap.add_argument("--places", type=Path, default=PLACES_CSV)
    ap.add_argument("--signgu", type=Path, default=SIGNGU_JSON, help="장소 id → 시군구 코드 JSON")
    ap.add_argument("--aliases", type=Path, default=ALIASES_CSV, help="합쳐서 사라진 id → 남긴 id 표")
    ap.add_argument("--apply", action="store_true", help="새 장소를 tour-places.csv 끝에 붙인다")
    args = ap.parse_args(argv)

    places = read_places(args.places)
    rows = read_manual(args.csv)
    aliases = {drop: keep for drop, (keep, _) in read_aliases(args.aliases).items()}
    new_rows, verdicts = manual_rows(rows, places, aliases=aliases)
    counts: dict[str, int] = {}
    for v in verdicts:
        counts[v["판정"]] = counts.get(v["판정"], 0) + 1
        if v["판정"] != "신규":
            print(f"  - {v['지역']} {v['이름']}: {v['판정']} {v['장소 id']} {v['장소 이름']}".rstrip())
    for n in new_rows:
        print(f"  + {n['id']} {n['이름(한국어)']} ({n['지역']} · {n['카테고리']})")
    print(f"표 {len(rows)}행 · {counts} · 장소 {len(places)} → {len(places) + len(new_rows)}곳")
    if not args.apply or not new_rows:
        print("--apply 없음: 파일은 그대로" if not args.apply else "새 장소가 없어 파일은 그대로")
        return 0
    append_rows(args.places, new_rows)
    codes = read_signgu(args.signgu)
    by_key = {(r.get("region") or "").strip() + "|" + (r.get("ko") or "").strip(): (r.get("signgu") or "").strip() for r in rows}
    for n in new_rows:
        code = by_key.get(n["지역"] + "|" + n["이름(한국어)"], "")
        codes[n["id"]] = code if re.fullmatch(r"\d{5}", code) else ""
    write_signgu(args.signgu, codes)
    print(f"붙였다: {args.places} · {args.signgu}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
