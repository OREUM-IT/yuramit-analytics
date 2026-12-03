# -*- coding: utf-8 -*-
"""사람이 좌표를 적은 장소 표(CSV)를 analysis/tour-places.csv에 새 장소로 추가한다(인증키 · 네트워크 없이).

(옮김, 2026-12-02) 장소 표는 yuramit-data(장소 정본)가 만들고 이 저장소는 tools/pull_places.py로 받기만 한다.
`python -m tools.add_manual_places` · `python tools/add_manual_places.py` 어느 쪽으로 실행해도 yuramit-data에서 할 일을 알려 주고
종료 코드 2로 멈춘다(tools/moved.py, 파일은 읽지도 쓰지도 않는다).
아래 설명과 함수는 정리 단계(11단계)까지 기록 · 시험(tools/fixtures/ 고정 픽스처)용으로 남긴다.

    python -m tools.add_manual_places                       # 후보 판정만 찍는다(파일은 바꾸지 않는다)
    python -m tools.add_manual_places --apply               # 새 장소를 tour-places.csv 끝에 붙이고 place_signgu.json에 시군구 코드를 넣는다
    python -m tools.add_manual_places --csv <표.csv> --apply

입력 표(기본 analysis/citytour_manual_places.csv, 앱 yuramit-frontend scripts/data/citytour-manual-places.csv와 같은 파일)의 열:
    region(지역) · stopName(시티투어 노선 표기) · tours(노선 수) · ko · en · cat · lat · lng · signgu(법정동 시군구 코드) · muni(시군구 이름) · desc · descEn\n    · nearOk(1이면 기존 장소 250m 안이어도 다른 곳으로 보고 넣는다. 사람이 확인한 이웃 장소)\n    · coord(좌표 근거. 비면 「좌표 수기 입력(지도 검증 필요, 날짜)」, 지오코딩한 표는 「카카오 로컬 좌표 …」)\n    · source(출처 앞 문구. 비면 「시티투어 경유지(n개 노선, 노선 표기 「…」)」. 연관 관광지 표 analysis/related_manual_places.csv는 「한국관광공사 연관 관광지(… 언급)」)
    · placeId(있으면 그 장소로 고정한다(기존(핀)). 처음 넣을 때 다른 장소로 판정됐지만 그 장소의 좌표를 나중에 고쳐 위치로는 더 못 잇는 행.
      지금은 analysis/treasure_places.csv의 보물 7행: 창평향교 명륜당 → 대성전, 물걸리 절터 4행 → 물걸리 삼층석탑, 희망리 2행 → 괘석리 사사자 삼층석탑)

새 장소 id(1번)와 위치 대조(2번)는 앱 yuramit-frontend scripts/add-manual-places.mjs와 같다. 이미 있는 장소 판정(0번)은 이 도구에
먼저 들어간 규칙이고 앱 스크립트에는 아직 같은 규칙이 없다. 그래서 같은 표라도 두 도구의 판정이 다를 수 있다(앱에 맞추는 일은 앱 쪽 몫).
  0. 이미 있는 장소는 저장된 id를 쓴다. id는 처음 넣을 때 한 번만 계산하고, 그 뒤에는 다시 계산한 값으로 새 장소를 만들지 않는다. 차례대로:
     - placeId 열이 있으면 그 장소다(기존(핀)). 합친 id면 남긴 장소로 따라가고, 장소 표 · 별칭 표에 없거나 뺀 id면 오류로 멈춘다.
     - 표의 지역 · 이름으로 계산한 id가 장소 표에 있으면 그 장소다(기존(id)).
     - 계산한 id가 합쳐서 사라진 id(analysis/place_aliases.csv의 drop)면 연쇄를 끝까지 따라간 남긴 장소(keep)다(기존(별칭)).
       별칭이 순환하거나 끝이 장소 표에 없으면 오류로 멈춘다. 사라진 id를 되살리지 않는다.
     - 계산한 id가 아주 뺀 장소(analysis/place_tombstones.csv, 장소 id 원장의 removed 42곳)면 넣지 않는다(뺀 장소(묘비)).
       되살리려면 사람이 묘비 표와 장소 id 원장을 먼저 고친다.
     - 장소 표에 같은 지역 · 같은 이름의 장소가 1km 안에 있으면 그 장소의 저장된 id를 쓴다(기존(이름)). 표의 지역 · 이름을 나중에 고친
       값에 맞춰 바꾸면(예: place_fixes로 도시를 대전에서 금산 · 영동 · 옥천으로 고친 6곳의 표 행) 다시 계산한 id가 저장된 id와 달라지는 데 대비한다.
       1km보다 멀면 같은 곳인지 알 수 없어 확인 필요로 남기고 새 장소도 만들지 않는다. --apply는 이런 행이 있으면 아무것도 쓰지 않고 멈춘다
       (같은 장소면 placeId를 적고, 다른 장소면 이름을 구별되게 적는다).
     위치 대조(2번)는 장소 표의 지금 좌표와 이번에 새로 넣는 행만 본다. 표에 적힌 처음 좌표는 쓰지 않는다(나중에 틀렸다고 고친 좌표에
     새 장소가 흡수되지 않게). 그래서 처음 판정이 처음 좌표에 기대던 행은 placeId로 고정했다.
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

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.clean_place_sources import clean_source  # noqa: E402
from tools.merge_same_places import ALIASES_CSV, read_aliases  # noqa: E402
from tools.add_popular_places import (  # noqa: E402
    COLUMNS,
    NEAR_SPOT_M,
    PLACES_CSV,
    SIGNGU_JSON,
    append_rows,
    match_by_location,
    meters,
    read_places,
    read_signgu,
    region_macro,
    stay_medians,
    write_signgu,
)

ROOT = Path(__file__).resolve().parents[1]
MANUAL_CSV = ROOT / "analysis" / "citytour_manual_places.csv"
TOMBSTONES_CSV = ROOT / "analysis" / "place_tombstones.csv"
DATE = "2026-10-03"
ID_PREFIX = "ctm"
SAME_NAME_M = NEAR_SPOT_M  # 같은 지역 · 이름 장소를 같은 곳으로 보는 거리 상한(1km)
CHECK = "확인 필요"  # 판정이 이 말로 시작하면 사람이 정한다(--apply가 멈춘다)


def manual_id(region: str, ko: str) -> str:
    """앱 scripts/add-manual-places.mjs manualId와 같다"""
    return ID_PREFIX + hashlib.sha1(f"{region}|{ko}".encode("utf-8")).hexdigest()[:8]


def read_manual(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def read_tombstones(path: Path = TOMBSTONES_CSV) -> dict[str, str]:
    """아주 뺀 장소 id → 이름(analysis/place_tombstones.csv). 파일이 없으면 빈 dict"""
    if not path.is_file():
        return {}
    with open(path, encoding="utf-8-sig", newline="") as f:
        return {r["id"].strip(): (r.get("ko") or "").strip() for r in csv.DictReader(f) if (r.get("id") or "").strip()}


def alias_target(pid: str, aliases: dict[str, str], active: set[str] | None = None) -> str:
    """합쳐서 사라진 id → 끝까지 따라간 남긴 id(연쇄 a → b → c).
    별칭이 순환하거나, active(장소 표 id)를 주었는데 끝 id가 그 안에 없으면 ValueError"""
    path = [pid]
    while pid in aliases:
        pid = aliases[pid]
        if pid in path:
            raise ValueError(f"place_aliases 순환: {' → '.join(path + [pid])}")
        path.append(pid)
    if active is not None and pid not in active:
        raise ValueError(f"place_aliases {' → '.join(path)}: 끝 id {pid}가 장소 표에 없다")
    return pid


class Known:
    """판정에 쓰는 id: 장소 표(이번에 넣는 행 포함) · 합친 id(drop → keep) · 아주 뺀 id"""

    def __init__(self, places: list[dict], aliases: dict[str, str] | None = None, tombstones: dict[str, str] | None = None):
        self.aliases = aliases or {}
        self.tombstones = tombstones or {}
        self.ids: set[str] = set()
        self.names: dict[str, str] = {}
        self.by_name: dict[tuple[str, str], list[dict]] = {}
        for p in places:
            self.add(p)

    def add(self, p: dict) -> None:
        self.ids.add(p["id"])
        self.names[p["id"]] = p["이름(한국어)"]
        self.by_name.setdefault((p["지역"].strip(), p["이름(한국어)"].strip()), []).append(p)

    def pinned(self, pin: str) -> str:
        """placeId 열의 id → 장소 표의 id(합친 id는 남긴 장소). 모르는 id · 뺀 id는 ValueError"""
        if pin in self.ids:
            return pin
        if pin in self.aliases:
            return alias_target(pin, self.aliases, self.ids)
        if pin in self.tombstones:
            raise ValueError(f"placeId {pin}({self.tombstones[pin]})는 아주 뺀 장소다")
        raise ValueError(f"placeId {pin}가 장소 표에도 별칭 표에도 없다")

    def existing(self, region: str, ko: str, lat: float, lng: float, pin: str = "") -> tuple[str, str] | None:
        """이미 있는 장소면 (판정, 장소 id). 새 장소를 만들지 않을 행도 여기서 판정한다(뺀 장소 · 확인 필요). 위치 대조(2번)는 하지 않는다"""
        if pin:
            return "기존(핀)", self.pinned(pin)
        pid = manual_id(region, ko)
        if pid in self.ids:
            return "기존(id)", pid
        if pid in self.aliases:
            return "기존(별칭)", alias_target(pid, self.aliases, self.ids)
        if pid in self.tombstones:
            return "뺀 장소(묘비)", pid
        same = []
        for p in self.by_name.get((region, ko), []):
            try:
                same.append((meters(lat, lng, float(p["위도"]), float(p["경도"])), p["id"]))
            except ValueError:
                continue
        if same:
            d, sid = min(same)
            if d <= SAME_NAME_M:
                return "기존(이름)", sid
            return f"{CHECK}(같은 지역 · 이름 장소가 {d / 1000:.1f}km 떨어짐)", sid
        return None

    def name(self, pid: str) -> str:
        return self.names.get(pid) or self.tombstones.get(pid, "")


def manual_rows(rows: list[dict], places: list[dict], date: str = DATE, aliases: dict[str, str] | None = None,
                tombstones: dict[str, str] | None = None) -> tuple[list[dict], list[dict]]:
    """표 행 → (새 장소 행, 판정표). 기존 장소와 겹치는 행은 판정표에만 남는다(순수 함수).
    aliases는 합쳐서 사라진 id → 남긴 id(analysis/place_aliases.csv), tombstones는 아주 뺀 id → 이름(analysis/place_tombstones.csv).
    별칭 순환 · 모르는 placeId는 ValueError"""
    stays = stay_medians(places)
    known = Known(places, aliases, tombstones)
    pool = list(places)  # 위치 대조: 장소 표의 지금 좌표 + 이번에 새로 넣는 행. 표에 적힌 처음 좌표는 넣지 않는다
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
        found = known.existing(region, ko, lat, lng, (r.get("placeId") or "").strip())
        if found:
            verdict.update(판정=found[0], **{"장소 id": found[1], "장소 이름": known.name(found[1])})
            verdicts.append(verdict)
            continue
        pid = manual_id(region, ko)
        near = None if (r.get("nearOk") or "").strip() == "1" else match_by_location(ko, lat, lng, pool)
        if near:
            verdict.update(판정="기존(위치)", **{"장소 id": near["id"], "장소 이름": known.name(near["id"]) or near["이름(한국어)"]})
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
        known.add(new)
        verdict.update(판정="신규", **{"장소 id": pid, "장소 이름": ko})
        verdicts.append(verdict)
    return new_rows, verdicts


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", type=Path, default=MANUAL_CSV, help="사람이 좌표를 적은 장소 표")
    ap.add_argument("--places", type=Path, default=PLACES_CSV)
    ap.add_argument("--signgu", type=Path, default=SIGNGU_JSON, help="장소 id → 시군구 코드 JSON")
    ap.add_argument("--aliases", type=Path, default=ALIASES_CSV, help="합쳐서 사라진 id → 남긴 id 표")
    ap.add_argument("--tombstones", type=Path, default=TOMBSTONES_CSV, help="아주 뺀 장소 id 표(되살리지 않는다)")
    ap.add_argument("--apply", action="store_true", help="새 장소를 tour-places.csv 끝에 붙인다")
    args = ap.parse_args(argv)

    places = read_places(args.places)
    rows = read_manual(args.csv)
    aliases = {drop: keep for drop, (keep, _) in read_aliases(args.aliases).items()}
    try:
        new_rows, verdicts = manual_rows(rows, places, aliases=aliases, tombstones=read_tombstones(args.tombstones))
    except ValueError as e:
        print(f"오류: {e}", file=sys.stderr)
        return 1
    counts: dict[str, int] = {}
    for v in verdicts:
        key = CHECK if v["판정"].startswith(CHECK) else v["판정"]
        counts[key] = counts.get(key, 0) + 1
        if v["판정"] != "신규":
            print(f"  - {v['지역']} {v['이름']}: {v['판정']} {v['장소 id']} {v['장소 이름']}".rstrip())
    for n in new_rows:
        print(f"  + {n['id']} {n['이름(한국어)']} ({n['지역']} · {n['카테고리']})")
    print(f"표 {len(rows)}행 · {counts} · 장소 {len(places)} → {len(places) + len(new_rows)}곳")
    if counts.get(CHECK):
        print(f"{CHECK} {counts[CHECK]}행: 같은 장소면 placeId 열에 그 id를, 다른 장소면 이름을 구별되게 적은 뒤 다시 돌린다")
        if args.apply:
            print("--apply 멈춤: 파일은 그대로", file=sys.stderr)
            return 1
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
    from tools.moved import stop

    sys.exit(stop("add_manual_places"))
