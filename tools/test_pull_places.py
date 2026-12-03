# -*- coding: utf-8 -*-
"""tools/pull_places.py 점검. python -m unittest tools.test_pull_places

- 이 저장소의 받은 장소 파일 · 입력 목록 · 입력 문서가 analysis/DATA_VERSION.json과 같다(설계 [소비자 고정])
- 임시 git 저장소를 yuramit-data 대신 써서 받기 · 다시 받기 · 멈춰야 할 때를 본다(네트워크 없이)
- 받은 English · 中文 · 日本語가 2026-12-03 결정대로다(Android 앱이 고른 영어 이름 17곳, 비운 공식 中文 · 日本語 7곳).
  yuramit-data 클론에 받은 커밋이 있으면 English가 그 커밋의 analytics 투영 · 정본 · 웹 투영과 같은지도 본다
- 받은 좌표에 Overture Maps 값이 있어 NOTICE와 yuramit-data와 같은 라이선스 전문(LICENSES/)을 둔다
- tools/에서 받은 장소 파일을 쓰는 것은 pull_places뿐이고, 장소 id를 만드는 코드가 없다(정리 단계 11단계, 설계 [소비자 고정]).
  id 점검은 이 저장소의 파일(git ls-files, 아직 add 하지 않은 새 파일 포함)만 읽어 저장소 뿌리의 .venv/ 등 무시된 폴더를 보지 않는다
"""
import contextlib
import csv
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import pull_places as pp

ROOT = Path(__file__).resolve().parents[1]
TAG = "places-v2026.12.02"


def csv_bytes(rows, crlf=False):
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\r\n" if crlf else "\n").writerows(rows)
    return b"\xef\xbb\xbf" + buf.getvalue().encode("utf-8")


def tour_row(pid, ko, cat="herit", lat="35.8", lng="129.2"):
    r = dict.fromkeys(pp.TOUR_COLUMNS, "")
    r.update({"id": pid, "권역": "경주", "지역": "경주", "이름(한국어)": ko, "English": ko, "카테고리": cat, "위도": lat, "경도": lng,
              "추천 체류(분)": "60"})
    return [r[c] for c in pp.TOUR_COLUMNS]


def release_files(**over):
    files = {
        "analytics/tour-places.csv": csv_bytes([pp.TOUR_COLUMNS, tour_row("a1", "불국사"), tour_row("a2", "첨성대", cat="heal")], crlf=True),
        "analytics/place_signgu.json": b'{\n"a1": "47130",\n"a2": "47130"\n}',
        "analytics/place_aliases.csv": csv_bytes([pp.ALIAS_COLUMNS, ["b1", "a1", "같은 곳"]]),
        "analytics/place_tombstones.csv": csv_bytes([pp.TOMBSTONE_COLUMNS, ["z9", "옛 장소", "폐업", "2026-10-04"]]),
    }
    files.update(over)
    return files


def git(folder, *args):
    return subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                           "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false", *args],
                          check=True, capture_output=True, text=True).stdout.strip()


@unittest.skipUnless(shutil.which("git"), "git이 없다")
class PullFromRepo(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.data = self.tmp / "yuramit-data"
        self.data.mkdir()
        git(self.data, "init", "-q")
        # 커밋한 바이트 그대로 git show로 나와야 한다. 사용자 · 시스템 설정(Git for Windows 기본 core.autocrlf=true,
        # 전역 text=auto)이 CRLF 투영 파일을 LF로 바꿔 커밋하지 않게 줄바꿈 변환을 끈다
        (self.data / ".git" / "info").mkdir(parents=True, exist_ok=True)
        (self.data / ".git" / "info" / "attributes").write_text("* -text\n", encoding="utf-8")
        self.root = self.tmp / "analytics"
        for d in ("analysis", "verification", "docs"):
            (self.root / d).mkdir(parents=True)
        old = csv_bytes([pp.TOUR_COLUMNS, tour_row("a1", "불국사", lat="35.80000")], crlf=True)
        (self.root / "analysis" / "tour-places.csv").write_bytes(old)
        inv = [{"file": "analysis/citytour.csv", "rows": 1, "columns": ["지역"], "encoding": "utf-8-sig", "sha256": "0" * 64},
               {"file": "analysis/tour-places.csv", "rows": 1, "columns": pp.TOUR_COLUMNS, "encoding": "utf-8-sig",
                "sha256": hashlib.sha256(old).hexdigest()}]
        (self.root / pp.INVENTORY).write_text(pp.dumps(inv), encoding="utf-8")
        index = ["# 입력 데이터 목록", "", "| 파일 | 행 수 | 열 수 | SHA256 |", "|---|---:|---:|---|"]
        for target in sorted(pp.FILES.values()):
            cols = "2 (id, 코드)" if target.endswith(".json") else "3"
            index.append(f"| [{target}](../{target}) | 1 | {cols} | `{'0' * 64}` |")
        (self.root / pp.INDEX).write_text("\n".join(index) + "\n", encoding="utf-8")

    def commit(self, files, manifest_files=None, tag=None):
        for rel, data in files.items():
            path = self.data / "data" / "derived" / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        listed = {f"data/derived/{rel}": {"sha256": hashlib.sha256(data).hexdigest(), "rows": 0} for rel, data in files.items()}
        listed.update(manifest_files or {})
        manifest = {"inputsSha": "f" * 64, "files": listed, "counts": {"total": 4, "active": 2, "merged": 1, "removed": 1}}
        (self.data / pp.MANIFEST).write_text(json.dumps(manifest), encoding="utf-8")
        git(self.data, "add", "-A")
        git(self.data, "commit", "-q", "-m", "places")
        if tag:
            git(self.data, "tag", tag)
        return git(self.data, "rev-parse", "HEAD")

    def analysis_bytes(self):
        return {t: (self.root / t).read_bytes() if (self.root / t).is_file() else None for t in pp.FILES.values()}

    def test_pull_by_tag_then_repull_is_noop(self):
        files = release_files()
        commit = self.commit(files, tag=TAG)
        release, changed, diff = pp.pull(self.root, self.data, TAG)
        self.assertEqual((release["tag"], release["commit"]), (TAG, commit))
        for rel, target in pp.FILES.items():
            self.assertEqual((self.root / target).read_bytes(), files[rel], target)
        dv = json.loads((self.root / pp.DATA_VERSION).read_text(encoding="utf-8"))
        self.assertEqual(list(dv), ["tag", "commit", "inputsSha", "files"])
        self.assertEqual((dv["tag"], dv["commit"], dv["inputsSha"]), (TAG, commit, "f" * 64))
        self.assertEqual(dv["files"]["analytics/tour-places.csv"],
                         {"target": "analysis/tour-places.csv", "sha256": hashlib.sha256(files["analytics/tour-places.csv"]).hexdigest()})
        self.assertEqual(sorted(changed), sorted([*pp.FILES.values(), pp.DATA_VERSION, pp.INVENTORY, pp.INDEX]))
        self.assertIn("새 id 1: a2", diff)
        self.assertIn("위도 표기만 1행(값 같음)", diff)
        self.assertEqual(pp.problems(self.root), [])
        # 입력 목록: 있던 tour-places 항목은 고치고, 없던 별칭 · 묘비 CSV는 더한다. 다른 항목과 시군구 JSON은 그대로
        inv = {e["file"]: e for e in json.loads((self.root / pp.INVENTORY).read_text(encoding="utf-8"))}
        self.assertEqual(inv["analysis/tour-places.csv"]["rows"], 2)
        self.assertEqual(inv["analysis/place_aliases.csv"]["columns"], pp.ALIAS_COLUMNS)
        self.assertEqual(inv["analysis/citytour.csv"]["sha256"], "0" * 64)
        self.assertNotIn("analysis/place_signgu.json", inv)
        self.assertIn("| [analysis/place_signgu.json](../analysis/place_signgu.json) | 2 | 2 (id, 코드) |",
                      (self.root / pp.INDEX).read_text(encoding="utf-8"))
        # 같은 커밋을 커밋 sha로 다시 받으면 바뀌는 파일이 없고 태그도 그대로
        _, again, diff2 = pp.pull(self.root, self.data, commit)
        self.assertEqual((again, diff2), ([], ["바뀐 칸 없음"]))
        self.assertEqual(json.loads((self.root / pp.DATA_VERSION).read_text(encoding="utf-8"))["tag"], TAG)

    def test_new_commit_without_tag(self):
        self.commit(release_files(), tag=TAG)
        files = release_files(**{"analytics/tour-places.csv": csv_bytes(
            [pp.TOUR_COLUMNS, tour_row("a2", "첨성대", cat="sea"), tour_row("a1", "불국사")], crlf=True)})
        commit = self.commit(files)
        pp.pull(self.root, self.data, TAG)
        release, changed, diff = pp.pull(self.root, self.data, commit)
        self.assertIsNone(release["tag"])
        self.assertEqual(sorted(changed), sorted(["analysis/tour-places.csv", pp.DATA_VERSION, pp.INVENTORY, pp.INDEX]))
        self.assertEqual(diff, ["카테고리 1행", "행 순서가 바뀜"])

    def assertStops(self, ref, message):
        before = self.analysis_bytes()
        with self.assertRaises(pp.PullError) as e:
            pp.pull(self.root, self.data, ref)
        self.assertIn(message, str(e.exception))
        self.assertEqual(self.analysis_bytes(), before)
        self.assertFalse((self.root / pp.DATA_VERSION).exists())

    def test_sha_mismatch_stops(self):
        bad = {"data/derived/analytics/tour-places.csv": {"sha256": "0" * 64}}
        self.assertStops(self.commit(release_files(), manifest_files=bad), "sha256이 manifest와 다릅니다")

    def test_unknown_analytics_file_stops(self):
        extra = {"data/derived/analytics/new.csv": {"sha256": "0" * 64}}
        self.assertStops(self.commit(release_files(), manifest_files=extra), "받을 자리를 정하지 않은")

    def test_unknown_ref_stops(self):
        self.commit(release_files())
        self.assertStops("places-v1999.01.01", "places-v1999.01.01가 없습니다")

    def test_table_shape_stops(self):
        cases = {
            "별칭 b1 → nope": {"analytics/place_aliases.csv": csv_bytes([pp.ALIAS_COLUMNS, ["b1", "nope", "x"]])},
            "묘비 a2": {"analytics/place_tombstones.csv": csv_bytes([pp.TOMBSTONE_COLUMNS, ["a2", "첨성대", "x", "2026-10-04"]])},
            "place_signgu.json 키": {"analytics/place_signgu.json": b'{\n"a1": "47130"\n}'},
            "머리글이 다릅니다": {"analytics/tour-places.csv": csv_bytes([pp.TOUR_COLUMNS[:-1], tour_row("a1", "불국사")[:-1]])},
            "겹칩니다": {"analytics/tour-places.csv": csv_bytes([pp.TOUR_COLUMNS, tour_row("a1", "불국사"), tour_row("a1", "첨성대")])},
        }
        for message, over in cases.items():
            with self.subTest(message):
                self.assertStops(self.commit(release_files(**over)), message)

    def test_check_finds_local_edit(self):
        self.commit(release_files(), tag=TAG)
        pp.pull(self.root, self.data, TAG)
        path = self.root / "analysis" / "tour-places.csv"
        path.write_bytes(path.read_bytes().replace("불국사".encode(), "불국사 ".encode()))
        self.assertEqual(len(pp.problems(self.root)), 1)
        self.assertIn("analysis/tour-places.csv sha256", pp.problems(self.root)[0])


class ReceivedFiles(unittest.TestCase):
    """이 저장소에 커밋된 받은 파일(설계 [소비자 고정])"""

    def test_matches_data_version(self):
        self.assertEqual(pp.problems(ROOT), [])

    def test_received_tables_are_readable(self):
        files = {rel: (ROOT / target).read_bytes() for rel, target in pp.FILES.items()}
        self.assertEqual(pp.validate(files), [])

    def test_check_cli(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(pp.main(["--check"]), 0)
        self.assertIn("DATA_VERSION과 같다", out.getvalue())


# 2026-12-03 사용자 결정 (1): 공식 영어 이름 자리를 Android 앱이 고른 이름으로 고친 17곳(yuramit-data 8단계에서 흡수)은
# 그 이름을 English에 쓴다(웹과 같다). 결정이 바뀌면 yuramit-data에서 고친 뒤 다시 받고 이 표를 같이 고친다
ANDROID_EN = {
    "ctt111": "Seosan Dongbu Traditional Market Pocket Park",
    "ctt234": "Taean National Maritime Museum",
    "ctt281": "Gonggi Village Cypress Forest",
    "ctt283": "2018 PyeongChang Winter Olympics Memorial Hall",
    "rs2": "Sono Calm Del Pino",
    "rs3": "Sono Belle Del Pino",
    "rs11": "Sono Felice Village Del Pino",
    "rs46": "High1 Resort Hill Condominium",
    "rs99": "Sono Belle Cheonan",
    "rs138": "High1 Resort Valley Condominium",
    "rs186": "Windy Hill Hotel & Resort",
    "rs215": "Inje Speedium Hotel",
    "rs432": "Hound Hotel Mokpo Peace Plaza",
    "rs503": "Hotel Yaja Mokpo Peace Plaza",
    "rs508": "Sangju Silver Sand Beach Auto Campground",
    "rs525": "Gloucester Hotel KINTEX",
    "rs548": "Sono Belle Jeju New Building",
}
# 그 가운데 공식 中文 · 日本語가 다른 시설(상위 시설)의 이름이라 비운 7곳(yuramit-data 8단계). English도 위 이름으로 바뀌어
# 상위 시설 영어 이름이 아니다
CLEARED_ZH_JA = ("rs525", "rs186", "rs46", "rs138", "rs508", "rs215", "rs548")


def received_tour(root=ROOT):
    data = (root / pp.FILES[pp.TOUR]).read_bytes().decode("utf-8-sig")
    return {r["id"]: r for r in csv.DictReader(io.StringIO(data, newline=""))}


class ReceivedNames(unittest.TestCase):
    """받은 장소 표의 이름 열이 2026-12-03 결정대로다(yuramit-data 없이 돈다)"""

    @classmethod
    def setUpClass(cls):
        cls.tour = received_tour()

    def test_android_chosen_english_is_used(self):
        for pid, en in ANDROID_EN.items():
            with self.subTest(pid):
                row = self.tour[pid]
                self.assertEqual(row["English"], en)
                self.assertNotEqual(row["English"], row["이름(한국어)"])

    def test_cleared_official_zh_ja(self):
        self.assertLessEqual(set(CLEARED_ZH_JA), set(ANDROID_EN))
        for pid in CLEARED_ZH_JA:
            with self.subTest(pid):
                self.assertEqual((self.tour[pid]["中文"], self.tour[pid]["日本語"]), ("", ""))

    def test_english_never_empty(self):
        """공식 · 사람이 고친 · 앱이 고른(17곳) 영어 이름이 없으면 한국어 이름이다. 빈 칸은 없다"""
        self.assertEqual([pid for pid, r in self.tour.items() if not r["English"]], [])


@unittest.skipUnless(shutil.which("git"), "git이 없다")
class EnglishMatchesData(unittest.TestCase):
    """받은 English가 DATA_VERSION 커밋의 yuramit-data 투영과 같다. yuramit-data 클론(--data와 같은 차례: YURAMIT_DATA_DIR,
    ../yuramit-data)에 그 커밋이 없으면 건너뛴다"""

    @classmethod
    def setUpClass(cls):
        cls.commit = json.loads((ROOT / pp.DATA_VERSION).read_text(encoding="utf-8"))["commit"]
        try:
            cls.data = pp.data_dir(None)
            pp.git(cls.data, ["cat-file", "-e", f"{cls.commit}^{{commit}}"])
        except pp.PullError as e:
            raise unittest.SkipTest(f"yuramit-data 클론에 {cls.commit[:12]}가 없다: {e}")
        cls.tour = received_tour()

    def show(self, rel):
        return pp.git(self.data, ["show", f"{self.commit}:data/derived/{rel}"])

    def test_english_equals_analytics_projection(self):
        projected = {r["id"]: r["English"] for r in csv.DictReader(io.StringIO(self.show(pp.TOUR).decode("utf-8-sig"), newline=""))}
        self.assertEqual({pid: r["English"] for pid, r in self.tour.items()}, projected)

    def test_english_is_canonical_name(self):
        """English는 정본(places.json)의 한국어 이름이나 영어 이름 가운데 하나다. 17곳은 정본 영어 이름(nameEnSource=official)"""
        canon = {p["id"]: p for p in json.loads(self.show("places.json").decode("utf-8"))["places"]}
        for pid, r in self.tour.items():
            self.assertIn(r["English"], (canon[pid]["nameKo"], canon[pid]["nameEn"]), pid)
        for pid, en in ANDROID_EN.items():
            self.assertEqual((canon[pid]["nameEn"], canon[pid]["nameEnSource"]), (en, "official"), pid)

    def test_english_same_as_web(self):
        """한국어 이름으로 대신하지 않은 English는 웹 투영(web/planner/places.json · added-places.json)의 en과 같다"""
        web = {p["id"]: p["en"] for rel in ("web/planner/places.json", "web/planner/added-places.json")
               for p in json.loads(self.show(rel).decode("utf-8"))}
        for pid in ANDROID_EN:
            self.assertEqual(web[pid], ANDROID_EN[pid], pid)
        differ = sorted(pid for pid, r in self.tour.items() if r["English"] != r["이름(한국어)"] and web.get(pid) != r["English"])
        self.assertEqual(differ, [])


# yuramit-data LICENSES/와 바이트까지 같은 라이선스 전문(Overture 좌표, NOTICE)
LICENSE_SHA256 = {
    "LICENSES/Apache-2.0.txt": "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30",
    "LICENSES/CDLA-Permissive-2.0.txt": "4531a67d443284d93ffed0803df5b10634aff21c3d77e381f2d48af01d875868",
}


class OvertureNotice(unittest.TestCase):
    """받은 장소 표에 Overture Maps 좌표가 있으므로 NOTICE와 라이선스 전문을 둔다(yuramit-data NOTICE와 같은 범위 표기)"""

    def test_license_texts(self):
        for rel, digest in LICENSE_SHA256.items():
            self.assertEqual(hashlib.sha256((ROOT / rel).read_bytes()).hexdigest(), digest, rel)

    def test_notice_names_received_table_and_licenses(self):
        notice = (ROOT / "NOTICE").read_text(encoding="utf-8")
        for needle in ("© Overture Maps Foundation", "CDLA-Permissive-2.0", "Apache-2.0", pp.FILES[pp.TOUR], *LICENSE_SHA256):
            self.assertIn(needle, notice)

    @unittest.skipUnless(shutil.which("git"), "git이 없다")
    def test_same_as_data_licenses(self):
        """yuramit-data 클론에 DATA_VERSION 커밋이 있으면 그 커밋의 LICENSES/와 바이트까지 같다"""
        commit = json.loads((ROOT / pp.DATA_VERSION).read_text(encoding="utf-8"))["commit"]
        try:
            data = pp.data_dir(None)
            for rel in LICENSE_SHA256:
                self.assertEqual((ROOT / rel).read_bytes(), pp.git(data, ["show", f"{commit}:{rel}"]), rel)
        except pp.PullError as e:
            self.skipTest(f"yuramit-data 클론에 {commit[:12]}가 없다: {e}")


CODE_SUFFIXES = (".py", ".js", ".cjs", ".mjs", ".ts", ".ipynb")
CTM_LITERALS = ('"ctm', "'ctm", "`ctm")
SHA1 = re.compile(r"sha-?1(?!\d)", re.IGNORECASE)


def repo_files(root=ROOT):
    """이 저장소의 파일: git이 추적하는 파일과 아직 git add 하지 않은 새 파일(git ls-files --cached --others
    --exclude-standard, 저장소 뿌리 기준 / 경로, 정렬). .gitignore가 무시하는 곳(저장소 뿌리의 .venv/ · venv/,
    node_modules/, __pycache__/ 등)과 지웠지만 커밋하지 않은 파일은 넣지 않는다. git 체크아웃이 아니면 None"""
    try:
        r = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                           capture_output=True)
    except OSError:
        return None
    if r.returncode != 0:
        return None
    rels = set(filter(None, r.stdout.decode("utf-8").split("\0")))  # 충돌 중인 파일은 단계마다 한 번씩 나온다
    return sorted(rel for rel in rels if (root / rel).is_file())


def code_text(path):
    """코드로 읽을 글. 노트북(.ipynb)은 코드 셀 source만 잇는다(출력의 그림 base64 등은 코드가 아니다)"""
    text = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix != ".ipynb":
        return text
    try:
        cells = json.loads(text)["cells"]
    except (ValueError, KeyError, TypeError):
        return text
    return "".join(s if isinstance(s, str) else "".join(s)
                   for s in (c.get("source", "") for c in cells if c.get("cell_type") == "code"))


def mints_place_id(text):
    """수기 장소 id(ctm + sha1 앞 8자리)를 만드는 코드로 보이는가: ctm으로 시작하는 글자 상수가 있거나,
    sha1(SHA1 · sha-1)과 ctm이 한 글에 함께 있다. ctm과 상관없는 해시 코드는 걸리지 않는다"""
    return any(k in text for k in CTM_LITERALS) or ("ctm" in text and SHA1.search(text) is not None)


class PlaceWriters(unittest.TestCase):
    """정리 단계(11단계) 뒤 tools/에서 받은 장소 파일을 다루는 것은 pull_places(와 그 시험)뿐이다(설계 [소비자 고정]).
    새 도구가 장소 표를 읽어야 하면 쓰지 않는 것을 확인하고 READERS에 더한다. 장소를 더하거나 고치는 일은 yuramit-data에서"""

    READERS: set[str] = set()

    def test_only_pull_places_touches_received_files(self):
        names = [Path(t).name for t in pp.FILES.values()] + [Path(pp.DATA_VERSION).name]
        found = sorted(p.name for p in (ROOT / "tools").glob("*.py")
                       if p.name not in {"pull_places.py", "test_pull_places.py"} | self.READERS
                       and any(n in p.read_text(encoding="utf-8") for n in names))
        self.assertEqual(found, [])

    def test_no_place_id_minting(self):
        """수기 장소 id(ctm<sha1(지역|이름) 앞 8자리>)를 만드는 코드가 이 저장소에 없다(id는 yuramit-data가 만든다).
        이 저장소의 파일(repo_files)만 읽으므로 저장소 뿌리의 .venv/ · venv/ 같은 무시된 폴더는 보지 않는다"""
        files = repo_files()
        if files is None:
            self.skipTest("git 체크아웃이 아니라 이 저장소의 파일 목록(git ls-files)을 구할 수 없다")
        me = Path(__file__).resolve().relative_to(ROOT).as_posix()
        found = [rel for rel in files if rel.endswith(CODE_SUFFIXES) and rel != me
                 and mints_place_id(code_text(ROOT / rel))]
        self.assertEqual(found, [])

    def test_minting_pattern(self):
        """ctm으로 시작하는 글자 상수, 또는 sha1과 ctm이 한 파일에 함께 있으면 id를 만드는 코드로 본다.
        ctm과 상관없는 해시 코드(파일 sha1 등)는 걸리지 않는다"""
        minting = ['pid = "ctm" + hashlib.sha1(f"{region}|{name}".encode()).hexdigest()[:8]',
                   "pid = f'ctm{digest[:8]}'",
                   "const id = `ctm${createHash('sha1').update(key).digest('hex').slice(0, 8)}`",
                   "PREFIX = PREFIXES['manual']  # ctm\npid = PREFIX + hashlib.new('SHA1', key).hexdigest()[:8]"]
        other = ["digest = hashlib.sha1(data).hexdigest()",
                 "const h = crypto.createHash('sha1')",
                 "# ctm ids come from yuramit-data\nrows = [r for r in rows if r['id'].startswith(PREFIX)]",
                 "digest = hashlib.sha256(data).hexdigest()"]
        for text in minting:
            self.assertTrue(mints_place_id(text), text)
        for text in other:
            self.assertFalse(mints_place_id(text), text)

    def test_notebook_outputs_are_not_code(self):
        """노트북은 코드 셀만 읽는다. 출력(그림 base64 등)에 우연히 ctm · sha1 글자가 나와도 걸리지 않는다"""
        nb = {"cells": [{"cell_type": "markdown", "source": ["'ctm' 설명\n"]},
                        {"cell_type": "code", "source": ["import hashlib\n", "x = 1\n"],
                         "outputs": [{"data": {"image/png": "iVBORctmQsha1AAA"}}]}],
              "nbformat": 4}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.ipynb"
            path.write_text(json.dumps(nb), encoding="utf-8")
            self.assertEqual(code_text(path), "import hashlib\nx = 1\n")
            self.assertFalse(mints_place_id(code_text(path)))
            nb["cells"][1]["source"] = 'pid = "ctm" + h[:8]'
            path.write_text(json.dumps(nb), encoding="utf-8")
            self.assertTrue(mints_place_id(code_text(path)))
            path.write_text("{", encoding="utf-8")  # JSON이 아니면 파일 전체를 읽는다
            self.assertEqual(code_text(path), "{")

    @unittest.skipUnless(shutil.which("git"), "git이 없다")
    def test_repo_files_skip_ignored(self):
        """추적하는 파일과 아직 git add 하지 않은 새 파일은 읽고, .gitignore가 무시하는 .venv/ · venv/ · node_modules/ ·
        __pycache__/ 와 지웠지만 커밋하지 않은 파일은 읽지 않는다. git 저장소가 아니면 None"""
        mint = 'pid = "ctm" + hashlib.sha1(key).hexdigest()[:8]\n'
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "analytics"
            repo.mkdir()
            with mock.patch.dict(os.environ, {"GIT_CEILING_DIRECTORIES": tmp}):  # 임시 폴더 위의 저장소를 찾지 않게
                self.assertIsNone(repo_files(repo))
            git(repo, "init", "-q")
            files = {".gitignore": (ROOT / ".gitignore").read_text(encoding="utf-8"),
                     "tools/old.py": "x = 1\n", "tools/gone.py": mint, "tools/new_tool.py": mint,
                     ".venv/lib/python3.12/site-packages/pip/auth.py": mint, "venv/lib/x.py": mint,
                     "node_modules/a/index.js": mint, "tools/__pycache__/old.cpython-312.pyc": mint}
            for rel, text in files.items():
                (repo / rel).parent.mkdir(parents=True, exist_ok=True)
                (repo / rel).write_text(text, encoding="utf-8")
            git(repo, "add", ".gitignore", "tools/old.py", "tools/gone.py")
            (repo / "tools/gone.py").unlink()
            self.assertEqual(repo_files(repo), [".gitignore", "tools/new_tool.py", "tools/old.py"])


if __name__ == "__main__":
    unittest.main()
