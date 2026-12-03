# -*- coding: utf-8 -*-
"""tools/pull_places.py · tools/moved.py 점검. python -m unittest tools.test_pull_places

- 이 저장소의 받은 장소 파일 · 입력 목록 · 입력 문서가 analysis/DATA_VERSION.json과 같다(설계 [소비자 고정])
- 임시 git 저장소를 yuramit-data 대신 써서 받기 · 다시 받기 · 멈춰야 할 때를 본다(네트워크 없이)
- 옮긴 장소 표 도구는 실행하면 안내만 내고 장소 표를 건드리지 않는다
"""
import contextlib
import csv
import hashlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools import moved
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


class MovedTools(unittest.TestCase):
    """옮긴 장소 표 도구는 실행하면 안내만 내고(종료 코드 2) 장소 표를 건드리지 않는다"""

    def test_every_place_writer_is_stopped(self):
        writers = {p.stem for p in (ROOT / "tools").glob("*.py")
                   if p.stem.startswith(("add_", "apply_", "merge_", "clean_")) or p.stem == "verify_coords"}
        self.assertEqual(writers, set(moved.INSTEAD))

    def test_run_prints_notice(self):
        """`python -m tools.<도구>`와 `python tools/<도구>.py`(스크립트 방식) 모두 안내 · 종료 코드 2"""
        before = {t: (ROOT / t).read_bytes() for t in pp.FILES.values()}
        for tool in sorted(moved.INSTEAD):
            for how, cmd in (("-m", ["-m", f"tools.{tool}"]), ("script", [f"tools/{tool}.py"])):
                with self.subTest(tool=tool, how=how):
                    r = subprocess.run([sys.executable, *cmd, "--apply"], cwd=ROOT, capture_output=True, text=True)
                    self.assertEqual(r.returncode, 2, r.stderr)
                    self.assertIn(f"tools/{tool}.py는 yuramit-data로 옮겼습니다", r.stderr)
                    self.assertIn("python -m tools.pull_places", r.stderr)
                    self.assertNotIn("Traceback", r.stderr)
        self.assertEqual({t: (ROOT / t).read_bytes() for t in pp.FILES.values()}, before)


if __name__ == "__main__":
    unittest.main()
