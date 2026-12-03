# -*- coding: utf-8 -*-
"""tools/add_manual_places.py 점검. python -m unittest tools.test_add_manual_places"""
import contextlib
import csv
import io
import shutil
import tempfile
import unittest
from pathlib import Path

from tools import add_manual_places as m
from tools.add_popular_places import COLUMNS

# 고정 픽스처: 1단계(PR #31) 장소 표 사본. 실제 analysis/ 장소 표는 yuramit-data에서 받아 바뀐다(tools/fixtures/README.md)
FIXTURES = Path(__file__).resolve().parent / "fixtures"


def place(pid, region, ko, lat, lng, cat="herit", stay="60", macro="경주"):
    p = {c: "" for c in COLUMNS}
    p.update({"id": pid, "권역": macro, "지역": region, "이름(한국어)": ko, "카테고리": cat, "위도": str(lat), "경도": str(lng), "추천 체류(분)": stay})
    return p


POOL = [
    place("gj1", "경주", "효우당", 35.8923, 129.1786, cat="stay", stay="180"),
    place("gj2", "경주", "첨성대", 35.8347, 129.219, stay="40"),
    place("gj3", "경주", "대릉원", 35.8389, 129.2126, stay="80"),
]


def row(**over):
    r = {"region": "경주", "stopName": "새정원", "tours": "2", "ko": "새정원", "en": "Sae Garden", "cat": "heal",
         "lat": "35.9000", "lng": "129.3000", "signgu": "47130", "muni": "경주시", "desc": "새로 적은 정원", "descEn": "A newly listed garden"}
    r.update(over)
    return r


class ManualId(unittest.TestCase):
    def test_same_as_app(self):
        # 앱 scripts/add-manual-places.mjs manualId("경주", "새정원")와 같은 값
        self.assertEqual(m.manual_id("경주", "새정원"), "ctm" + __import__("hashlib").sha1("경주|새정원".encode()).hexdigest()[:8])
        self.assertRegex(m.manual_id("경주", "새정원"), r"^ctm[0-9a-f]{8}$")
        self.assertNotEqual(m.manual_id("경주", "새정원"), m.manual_id("부산", "새정원"))


class ManualRows(unittest.TestCase):
    def test_new_row_fields(self):
        new, verdicts = m.manual_rows([row()], POOL, date="2026-10-03")
        self.assertEqual([v["판정"] for v in verdicts], ["신규"])
        self.assertEqual(len(new), 1)
        n = new[0]
        self.assertEqual(n["id"], m.manual_id("경주", "새정원"))
        self.assertEqual((n["권역"], n["지역"], n["이름(한국어)"], n["English"], n["카테고리"]), ("경주", "경주", "새정원", "Sae Garden", "heal"))
        self.assertEqual((n["위도"], n["경도"], n["추천 체류(분)"]), ("35.90000", "129.30000", "60"))
        self.assertEqual(n["출처"], "시티투어 경유지(2개 노선) · 주소 기준 좌표")  # 작업 기록은 지운다(clean_place_sources)
        self.assertEqual(n["설명"], "새로 적은 정원")
        self.assertEqual(list(n), COLUMNS)

    def test_median_stay_and_default_desc(self):
        new, _ = m.manual_rows([row(cat="herit", desc="")], POOL)
        self.assertEqual(new[0]["추천 체류(분)"], "60")  # herit 중앙값 (40, 80) → 60
        self.assertEqual(new[0]["설명"], "경주 시티투어 경유지(2개 노선)")

    def test_skips(self):
        rows = [
            row(ko="첨성대 옆", lat="35.8348", lng="129.2195"),  # 250m 안
            row(),
            row(ko="새정원", stopName="새정원(중복)"),  # 같은 id
            row(ko="좌표없음", lat=""),
            row(ko="먼곳", lat="35.9001", lng="129.3001"),  # 방금 넣은 새정원 옆
        ]
        new, verdicts = m.manual_rows(rows, POOL)
        self.assertEqual([n["이름(한국어)"] for n in new], ["새정원"])
        self.assertEqual([v["판정"] for v in verdicts], ["기존(위치)", "신규", "기존(id)", "빈 이름 · 지역 · 좌표", "기존(위치)"])
        self.assertEqual(verdicts[0]["장소 id"], "gj2")
        self.assertEqual(verdicts[4]["장소 이름"], "새정원")

    def test_source_column(self):
        new, _ = m.manual_rows([row(source="한국관광공사 연관 관광지(기존 장소 설명에 3회 언급)")], POOL, date="2026-10-03")
        self.assertEqual(new[0]["출처"], "한국관광공사 연관 관광지 · 주소 기준 좌표")

    def test_coord_column(self):
        # coord 열이 있으면 출처의 좌표 근거가 그 문구(앱 add-manual-places.mjs와 같다)
        places = [place("gj1", "경주", "불국사", 35.79, 129.33)]
        new, _ = m.manual_rows([row(coord="카카오 로컬 좌표(주소 · 장소 검색, 2026-10-04)")], places)
        self.assertIn("카카오 로컬 좌표", new[0]["출처"])
        self.assertNotIn("좌표 수기 입력", new[0]["출처"])

    def test_near_ok(self):
        near = row(ko="첨성대 옆", lat="35.8348", lng="129.2195")
        self.assertEqual(m.manual_rows([near], POOL)[0], [])
        new, verdicts = m.manual_rows([dict(near, nearOk="1")], POOL)
        self.assertEqual([n["이름(한국어)"] for n in new], ["첨성대 옆"])
        self.assertEqual(verdicts[0]["판정"], "신규")

    def test_near_with_name_overlap(self):
        new, verdicts = m.manual_rows([row(ko="경주 첨성대", lat="35.8397", lng="129.219")], POOL)  # 약 550m · 이름 겹침
        self.assertEqual(new, [])
        self.assertEqual(verdicts[0]["장소 id"], "gj2")


class StoredId(unittest.TestCase):
    """이미 있는 장소는 저장된 id를 쓴다(id를 다시 계산해 새 장소를 만들지 않는다)"""

    def test_stored_id_by_region_and_name(self):
        # 표 행의 도시를 고친 도시로 바꾸면 다시 계산한 id가 저장된 id(옛 도시로 계산한 값)와 다르다. 1km 안의 같은 지역 · 이름 장소는 그 장소다
        stored = place(m.manual_id("대전", "칠백의총"), "금산", "칠백의총", 36.1, 127.5)
        rows = [row(region="금산", ko="칠백의총", lat="36.105", lng="127.5")]  # 약 560m
        self.assertNotEqual(m.manual_id("금산", "칠백의총"), stored["id"])
        new, verdicts = m.manual_rows(rows, POOL + [stored])
        self.assertEqual(new, [])
        self.assertEqual((verdicts[0]["판정"], verdicts[0]["장소 id"]), ("기존(이름)", stored["id"]))

    def test_same_name_far_needs_check(self):
        # 같은 지역 · 이름 장소가 1km보다 멀면 같은 곳인지 모른다: 흡수하지도 새로 만들지도 않고 사람에게 넘긴다
        stored = place(m.manual_id("대전", "칠백의총"), "금산", "칠백의총", 36.1, 127.5)
        rows = [row(region="금산", ko="칠백의총", lat="36.5", lng="127.9")]  # 약 56km
        new, verdicts = m.manual_rows(rows, POOL + [stored])
        self.assertEqual(new, [])
        self.assertTrue(verdicts[0]["판정"].startswith(m.CHECK), verdicts[0]["판정"])
        self.assertEqual(verdicts[0]["장소 id"], stored["id"])
        # 같은 장소로 확인하면 placeId로 고정한다
        new, verdicts = m.manual_rows([dict(rows[0], placeId=stored["id"])], POOL + [stored])
        self.assertEqual((new, verdicts[0]["판정"], verdicts[0]["장소 id"]), ([], "기존(핀)", stored["id"]))

    def test_merged_id_is_not_revived(self):
        # 합쳐서 사라진 id(place_aliases.csv drop)는 다시 넣지 않고 남긴 장소로 본다. 연쇄는 끝까지 따라간다
        pid = m.manual_id("경주", "새정원")
        new, verdicts = m.manual_rows([row()], POOL, aliases={pid: "gjx9", "gjx9": "gj3"})
        self.assertEqual(new, [])
        self.assertEqual((verdicts[0]["판정"], verdicts[0]["장소 id"], verdicts[0]["장소 이름"]), ("기존(별칭)", "gj3", "대릉원"))
        # 별칭표가 없으면 예전처럼 새 장소(앱과 같은 id)
        self.assertEqual([n["id"] for n in m.manual_rows([row()], POOL)[0]], [pid])

    def test_alias_cycle_or_dead_end_raises(self):
        with self.assertRaises(ValueError):
            m.alias_target("a", {"a": "b", "b": "a"})
        with self.assertRaises(ValueError):
            m.alias_target("a", {"a": "b"}, active={"gj1"})  # 끝 id가 장소 표에 없다
        self.assertEqual(m.alias_target("a", {"a": "b", "b": "gj1"}, active={"gj1"}), "gj1")
        self.assertEqual(m.alias_target("a", {}), "a")
        pid = m.manual_id("경주", "새정원")
        with self.assertRaises(ValueError):
            m.manual_rows([row()], POOL, aliases={pid: "gjx9", "gjx9": pid})

    def test_tombstone_is_not_revived(self):
        # 아주 뺀 장소(장소 id 원장 removed)의 지역 · 이름을 다시 적어도 그 id를 다시 내지 않는다(nearOk=1이어도)
        pid = m.manual_id("경주", "새정원")
        new, verdicts = m.manual_rows([row(nearOk="1")], POOL, tombstones={pid: "새정원"})
        self.assertEqual(new, [])
        self.assertEqual((verdicts[0]["판정"], verdicts[0]["장소 id"], verdicts[0]["장소 이름"]), ("뺀 장소(묘비)", pid, "새정원"))

    def test_pin(self):
        # placeId 열: 그 장소로 고정한다. 합친 id면 남긴 장소, 모르는 id · 뺀 id는 오류
        new, verdicts = m.manual_rows([row(placeId="gj2")], POOL)
        self.assertEqual((new, verdicts[0]["판정"], verdicts[0]["장소 id"], verdicts[0]["장소 이름"]), ([], "기존(핀)", "gj2", "첨성대"))
        new, verdicts = m.manual_rows([row(placeId="gjx9")], POOL, aliases={"gjx9": "gj3"})
        self.assertEqual((new, verdicts[0]["판정"], verdicts[0]["장소 id"]), ([], "기존(핀)", "gj3"))
        with self.assertRaises(ValueError):
            m.manual_rows([row(placeId="gj404")], POOL)
        with self.assertRaises(ValueError):
            m.manual_rows([row(placeId="ctmdead0001")], POOL, tombstones={"ctmdead0001": "뺀 곳"})

    def test_recorded_coordinates_are_not_used(self):
        # 표에 적힌 처음 좌표는 위치 대조에 쓰지 않는다: 첫째 장소의 좌표를 3km 옮긴(틀린 좌표를 고친) 뒤,
        # 옛 좌표 옆에 새로 적은 행은 새 장소다. 처음에 첫째 장소로 판정됐던 행은 placeId로 고정해야 같은 판정이 된다
        first = row(ko="물걸리 삼층석탑", lat="35.9000", lng="129.3000")
        second = row(ko="물걸리 석조대좌", lat="35.9000", lng="129.3000")
        fresh = row(ko="새로 넣을 정자", lat="35.9001", lng="129.3001")
        moved = place(m.manual_id("경주", "물걸리 삼층석탑"), "경주", "물걸리 삼층석탑", 35.927, 129.3)
        new, verdicts = m.manual_rows([first, second, fresh], POOL + [moved])
        self.assertEqual([v["판정"] for v in verdicts], ["기존(id)", "신규", "기존(위치)"])
        self.assertEqual([n["이름(한국어)"] for n in new], ["물걸리 석조대좌"])
        self.assertEqual(verdicts[2]["장소 이름"], "물걸리 석조대좌")  # 방금 넣은 행과 겹친다(옮긴 장소의 옛 좌표가 아니다)
        new, verdicts = m.manual_rows([first, dict(second, placeId=moved["id"]), fresh], POOL + [moved])
        self.assertEqual([v["판정"] for v in verdicts], ["기존(id)", "기존(핀)", "신규"])
        self.assertEqual([n["이름(한국어)"] for n in new], ["새로 넣을 정자"])


def write_places(path: Path, places: list[dict]) -> None:
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\r\n")
        w.writeheader()
        w.writerows(places)


def write_table(path: Path, rows: list[dict]) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
        w.writeheader()
        w.writerows(rows)


class Cli(unittest.TestCase):
    """확인 필요 · 오류가 있으면 --apply가 아무것도 쓰지 않고 종료 코드 1로 멈춘다"""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.places = self.tmp / "tour-places.csv"
        self.signgu = self.tmp / "place_signgu.json"
        self.aliases = self.tmp / "place_aliases.csv"
        self.tombs = self.tmp / "place_tombstones.csv"
        self.table = self.tmp / "table.csv"
        write_places(self.places, POOL + [place("gs1", "금산", "칠백의총", 36.1, 127.5)])
        self.signgu.write_text("{}", encoding="utf-8")
        self.aliases.write_text("drop,keep,reason\n", encoding="utf-8")
        self.tombs.write_text("id,ko,reason,removedAt\n", encoding="utf-8")

    def run_cli(self, *extra):
        argv = ["--csv", str(self.table), "--places", str(self.places), "--signgu", str(self.signgu),
                "--aliases", str(self.aliases), "--tombstones", str(self.tombs), *extra]
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = m.main(argv)
        return code, out.getvalue() + err.getvalue()

    def test_check_stops_apply(self):
        write_table(self.table, [row(), row(region="금산", ko="칠백의총", lat="36.5", lng="127.9")])
        before = self.places.read_bytes()
        code, out = self.run_cli()
        self.assertEqual(code, 0)  # 판정만 찍는 실행은 그대로 끝난다
        self.assertIn(m.CHECK, out)
        code, out = self.run_cli("--apply")
        self.assertEqual(code, 1)
        self.assertEqual(self.places.read_bytes(), before)
        # 같은 장소로 고정하면 나머지 새 장소만 붙는다
        write_table(self.table, [row(), row(region="금산", ko="칠백의총", lat="36.5", lng="127.9", placeId="gs1")])
        code, out = self.run_cli("--apply")
        self.assertEqual(code, 0, out)
        self.assertEqual([p["id"] for p in m.read_places(self.places)][-1], m.manual_id("경주", "새정원"))

    def test_alias_cycle_exits_1(self):
        pid = m.manual_id("경주", "새정원")
        self.aliases.write_text(f"drop,keep,reason\n{pid},gjx9,a\ngjx9,{pid},b\n", encoding="utf-8")
        write_table(self.table, [row()])
        before = self.places.read_bytes()
        code, out = self.run_cli("--apply")
        self.assertEqual(code, 1)
        self.assertIn("순환", out)
        self.assertEqual(self.places.read_bytes(), before)


class CommittedTables(unittest.TestCase):
    """커밋된 입력 표를 다시 돌려도 새 id가 생기지 않는다(합친 id · 뺀 id · 고친 장소를 되살리지 않는다).
    장소 표 · 별칭 · 묘비는 1단계 고정 픽스처다. 받은 정본 표와의 대조는 tools/test_pull_places.py가 한다"""

    def setUp(self):
        from tools.add_popular_places import read_places
        from tools.merge_same_places import read_aliases

        self.places = read_places(FIXTURES / "tour-places.csv")
        self.aliases = {drop: keep for drop, (keep, _) in read_aliases(FIXTURES / "place_aliases.csv").items()}
        self.tombstones = m.read_tombstones(FIXTURES / "place_tombstones.csv")
        # 수기 장소 표(지역 · 이름 · 좌표 열이 있는 analysis/*_places.csv). popular_manual_places · same_places는 장소 표가 아니다
        self.tables = sorted(p for p in (m.ROOT / "analysis").glob("*_places.csv") if {"region", "ko", "lat", "lng"} <= set((m.read_manual(p) or [{}])[0]))

    def test_rerun_mints_no_ids(self):
        self.assertEqual(len(self.tables), 22)
        for path in self.tables:
            with self.subTest(table=path.name):
                new, verdicts = m.manual_rows(m.read_manual(path), self.places, aliases=self.aliases, tombstones=self.tombstones)
                self.assertEqual([n["id"] for n in new], [])
                self.assertEqual([v["이름"] for v in verdicts if v["판정"].startswith(m.CHECK)], [])

    def test_tombstones_are_retired(self):
        # 묘비 id(장소 id 원장 removed 42곳)는 장소 표 · 별칭 표 어디에도 없다
        self.assertEqual(len(self.tombstones), 42)
        ids = {p["id"] for p in self.places}
        self.assertEqual(sorted(set(self.tombstones) & ids), [])
        self.assertEqual(sorted(set(self.tombstones) & (set(self.aliases) | set(self.aliases.values()))), [])
        for drop in self.aliases:
            self.assertIn(m.alias_target(drop, self.aliases, ids), ids)


if __name__ == "__main__":
    unittest.main()
