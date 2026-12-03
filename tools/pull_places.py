# -*- coding: utf-8 -*-
"""장소 표를 yuramit-data(장소 정본, OREUM-IT/yuramit-data)에서 받는다(장소 정본 이관 7단계, 2026-12-02).

이 저장소는 장소 목록 · 좌표 · 이름 · 분류 · 별칭 · 묘비를 만들지 않는다. 고칠 것은 yuramit-data에서 고친다
(`make place-add` · `make place-merge` · `make place-fix` → `make places`, yuramit-data docs/pipeline.md
「장소 정본 다루기」). 장소 표를 만들던 옛 도구(tools/add_* · apply_* · merge_same_places · clean_place_sources ·
verify_coords)와 그 안내(tools/moved.py) · 시험 픽스처(tools/fixtures/)는 정리 단계(11단계, 2026-12-03)에서 지웠다
(git 기록에 남아 있다). tools/에서 받은 장소 파일을 쓰는 것은 이 도구뿐이다(tools/test_pull_places.py가 본다).

    python -m tools.pull_places --ref <태그|커밋> [--data <yuramit-data 폴더>]   새 버전으로 받는다
    python -m tools.pull_places [--data <yuramit-data 폴더>]                     DATA_VERSION.json의 커밋을 다시 받는다
                                                                                (바뀐 파일이 없어야 정상)
    python -m tools.pull_places --check                                         받은 파일 · 입력 목록이 DATA_VERSION.json과
                                                                                같은지만 본다(git · yuramit-data 없이)

yuramit-data 폴더: --data → 환경변수 YURAMIT_DATA_DIR → 이 저장소 옆 ../yuramit-data. git 클론이어야 한다.

하는 일
  1. 그 커밋에서(작업 트리가 아니라 `git show <커밋>:<경로>`로) data/derived/places.manifest.json과
     data/derived/analytics/* 4개를 읽고, 파일마다 sha256이 manifest와 같은지 본다. 다르거나 빠지면 멈춘다.
     manifest에 FILES에 없는 analytics/ 파일이 있어도 멈춘다(받을 자리를 정하지 않은 새 파일)
  2. 분석이 읽는 꼴인지 본다: tour-places.csv 머리글 17열(run_analysis.py가 열 이름으로 읽는다), id 중복 · 빈 id 없음,
     place_signgu.json 키 = 장소 id, 별칭 keep은 장소 표에 있고 drop · 묘비 id는 장소 표에 없다.
     어긋나면 아무것도 쓰지 않고 멈춘다
  3. analysis/에 바이트 그대로 쓴다
  4. analysis/DATA_VERSION.json에 {tag, commit, inputsSha, files{투영 경로: {target, sha256}}}를 쓴다
     (yuramit-data `make data-version CONSUMER=analytics`, 웹 DATA_VERSION.json과 같은 꼴)
  5. verification/input_inventory.json과 docs/INPUT_DATA_INDEX.md의 받은 파일 줄(행 수 · 열 수 · sha256)을 맞춘다
  6. 장소 표가 무엇이 바뀌었는지 열별로 센다(좌표는 값이 같고 표기만 다른 것을 따로 센다)
그 뒤 `python -m unittest discover tools`를 돌리고 verification/release_manifest.csv를 다시 만들어 함께 커밋한다.

받는 값(yuramit-data docs/contract.md 「web/* · analytics/*」): 카테고리 = catFinal(앱과 같다), 中文 · 日本語 =
공식 이름만(앱이 옮긴 이름은 웹 번역 파일에만 있다, 2026-12-02 결정), 행 순서 = 웹 장소 순서, 좌표 = JS 숫자 표기.
English = 공식 영어 이름 또는 사람이 고친 영어 이름(yuramit-data places/fixes.csv field=name의 en), 둘 다 없으면
한국어 이름(2026-12-03 결정, 1단계 표와 같은 규칙. docs/RELEASE_NOTES.md 2026-12-03 「English 열을 1단계 규칙으로 받는다」).
공식 영어 이름 자리를 Android 앱이 고른 이름으로 고친 17곳(yuramit-data 8단계)은 그 이름을 쓴다(2026-12-03 결정, 웹과
같다. docs/RELEASE_NOTES.md 2026-12-03 「8단계 장소 표를 받는다」).
받은 표는 sha256으로 고정돼 있으므로 이 저장소에서 고치지 않는다. 고칠 것은 yuramit-data가 고친 뒤 다시 받는다.
분석 스냅숏(analysis/outputs_cosine/run_* · age_upgrade/results 등)은 다시 돌리지 않는다. 새 장소 표로 분석을
다시 하는 것은 따로 정한다.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_VERSION = "analysis/DATA_VERSION.json"
INVENTORY = "verification/input_inventory.json"
INDEX = "docs/INPUT_DATA_INDEX.md"
MANIFEST = "data/derived/places.manifest.json"
# 정본 투영 파일(data/derived 기준) → 이 저장소 자리
FILES = {
    "analytics/place_aliases.csv": "analysis/place_aliases.csv",
    "analytics/place_signgu.json": "analysis/place_signgu.json",
    "analytics/place_tombstones.csv": "analysis/place_tombstones.csv",
    "analytics/tour-places.csv": "analysis/tour-places.csv",
}
TOUR = "analytics/tour-places.csv"
TOUR_COLUMNS = ["id", "권역", "지역", "이름(한국어)", "English", "中文", "日本語", "카테고리", "카테고리명", "위도", "경도",
                "추천 체류(분)", "유네스코", "지정구역", "출처", "설명", "링크"]
ALIAS_COLUMNS = ["drop", "keep", "reason"]
TOMBSTONE_COLUMNS = ["id", "ko", "reason", "removedAt"]


class PullError(Exception):
    pass


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dumps(obj) -> str:
    """JSON.stringify(x, null, 2) + 줄바꿈과 같은 꼴(이 저장소 JSON 파일과 같다)"""
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"


def git(folder: Path, args: list[str]) -> bytes:
    r = subprocess.run(["git", "-C", str(folder), *args], capture_output=True)
    if r.returncode != 0:
        raise PullError(r.stderr.decode("utf-8", "replace").strip() or f"git {' '.join(args)} 실패")
    return r.stdout


def data_dir(arg: str | None, root: Path = ROOT) -> Path:
    folder = Path(arg or os.environ.get("YURAMIT_DATA_DIR") or root.parent / "yuramit-data").resolve()
    if not (folder / ".git").exists():
        raise PullError(f"yuramit-data 클론이 없습니다: {folder}\n"
                        "--data <폴더>나 YURAMIT_DATA_DIR 환경변수로 yuramit-data git 클론 경로를 주세요")
    return folder


def table(data: bytes) -> list[list[str]]:
    return list(csv.reader(io.StringIO(data.decode("utf-8-sig"), newline="")))


def read_release(folder: Path, ref: str) -> dict:
    """커밋 · 태그를 풀고 그 커밋의 manifest와 analytics 투영 파일을 읽어 sha256을 확인한다"""
    try:
        commit = git(folder, ["rev-parse", "--verify", f"{ref}^{{commit}}"]).decode().strip()
    except PullError:
        raise PullError(f"yuramit-data({folder})에 {ref}가 없습니다. git -C {folder} fetch로 받아 오세요") from None
    try:
        git(folder, ["rev-parse", "--verify", "--quiet", f"refs/tags/{ref}"])
        tag = ref
    except PullError:
        tag = None  # 태그가 아니라 커밋을 줬다
    manifest = json.loads(git(folder, ["show", f"{commit}:{MANIFEST}"]).decode("utf-8"))
    listed = manifest.get("files") or {}
    unknown = sorted(p for p in listed if p.startswith("data/derived/analytics/") and p[len("data/derived/"):] not in FILES)
    if unknown:
        raise PullError(f"manifest에 받을 자리를 정하지 않은 analytics 투영 파일이 있습니다: {', '.join(unknown)} "
                        "(tools/pull_places.py FILES)")
    files = {}
    for rel in FILES:
        meta = listed.get(f"data/derived/{rel}")
        if not meta:
            raise PullError(f"manifest에 data/derived/{rel}이 없습니다")
        data = git(folder, ["show", f"{commit}:data/derived/{rel}"])
        if sha256(data) != meta["sha256"]:
            raise PullError(f"data/derived/{rel} sha256이 manifest와 다릅니다: {sha256(data)} ≠ {meta['sha256']} "
                            "(yuramit-data에서 make places를 다시 돌려야 한다)")
        files[rel] = data
    return {"commit": commit, "tag": tag, "manifest": manifest, "files": files}


def validate(files: dict[str, bytes]) -> list[str]:
    """받은 파일이 분석 · 입력 목록이 읽는 꼴인지. 문제 목록(비면 통과)"""
    problems = []
    tour = table(files[TOUR])
    if not tour or tour[0] != TOUR_COLUMNS:
        problems.append(f"tour-places.csv 머리글이 다릅니다: {tour[0] if tour else '(빈 파일)'}")
        return problems
    bad_width = [i for i, r in enumerate(tour[1:], 2) if len(r) != len(TOUR_COLUMNS)]
    if bad_width:
        problems.append(f"tour-places.csv 열 수가 17이 아닌 줄: {bad_width[:5]}")
    ids = [r[0] for r in tour[1:]]
    dup = sorted({i for i in ids if ids.count(i) > 1}) if len(set(ids)) != len(ids) else []
    if "" in ids or dup:
        problems.append(f"tour-places.csv id가 비었거나 겹칩니다: {dup[:5]}")
    known = set(ids)
    signgu = json.loads(files["analytics/place_signgu.json"].decode("utf-8"))
    if set(signgu) != known:
        problems.append(f"place_signgu.json 키가 장소 id와 다릅니다: 없는 id {sorted(known - set(signgu))[:5]}, "
                        f"남는 키 {sorted(set(signgu) - known)[:5]}")
    aliases = table(files["analytics/place_aliases.csv"])
    if not aliases or aliases[0] != ALIAS_COLUMNS:
        problems.append("place_aliases.csv 머리글이 drop,keep,reason이 아닙니다")
    else:
        for r in aliases[1:]:
            drop, keep = (r + ["", ""])[:2]
            if len(r) != len(ALIAS_COLUMNS) or drop in known or keep not in known:
                problems.append(f"별칭 {drop} → {keep}: drop은 장소 표에 없고 keep은 있어야 합니다")
    tombs = table(files["analytics/place_tombstones.csv"])
    if not tombs or tombs[0] != TOMBSTONE_COLUMNS:
        problems.append("place_tombstones.csv 머리글이 id,ko,reason,removedAt이 아닙니다")
    else:
        drops = {r[0] for r in aliases[1:]} if aliases else set()
        for r in tombs[1:]:
            if not r or r[0] in known or r[0] in drops:
                problems.append(f"묘비 {r[0]}가 장소 표나 별칭 표에 있습니다")
    return problems


def data_version(release: dict) -> dict:
    """DATA_VERSION.json 값. 키 순서 tag · commit · inputsSha · files(투영 경로 순)"""
    listed = release["manifest"]["files"]
    files = {rel: {"target": FILES[rel], "sha256": listed[f"data/derived/{rel}"]["sha256"]} for rel in sorted(FILES)}
    return {"tag": release["tag"], "commit": release["commit"], "inputsSha": release["manifest"]["inputsSha"], "files": files}


def shape(target: str, data: bytes) -> tuple[int, list[str] | None]:
    """(행 수, CSV 열 이름). JSON(시군구 표)은 키 수와 None"""
    if target.endswith(".json"):
        return len(json.loads(data.decode("utf-8"))), None
    rows = table(data)
    return len(rows) - 1, rows[0]


def inventory_text(root: Path, received: dict[str, bytes]) -> str:
    """verification/input_inventory.json의 받은 CSV 항목(rows · columns · sha256)을 맞춘 글. 없는 항목은 끝에 더한다"""
    inv = json.loads((root / INVENTORY).read_text(encoding="utf-8"))
    for target, data in received.items():
        rows, cols = shape(target, data)
        if cols is None:
            continue  # 입력 목록은 CSV만 적는다(시군구 표는 docs/INPUT_DATA_INDEX.md에 있다)
        entry = next((e for e in inv if e["file"] == target), None)
        if entry is None:
            entry = {"file": target}
            inv.append(entry)
        entry.update({"rows": rows, "columns": cols, "encoding": "utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else "utf-8",
                      "sha256": sha256(data)})
    return dumps(inv)


def index_text(root: Path, received: dict[str, bytes]) -> str:
    """docs/INPUT_DATA_INDEX.md 표에서 받은 파일 줄의 행 수 · 열 수(CSV) · SHA256을 맞춘 글"""
    lines = (root / INDEX).read_text(encoding="utf-8").split("\n")
    for target, data in received.items():
        prefix = f"| [{target}](../{target}) |"
        at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
        if len(at) != 1:
            raise PullError(f"{INDEX}에 {target} 줄이 {len(at)}개입니다(1개여야 한다)")
        cells = lines[at[0]].split(" | ")
        rows, cols = shape(target, data)
        cells[1] = f"{rows:,}"
        if cols is not None:
            cells[2] = str(len(cols))
        cells[3] = f"`{sha256(data)}` |"
        lines[at[0]] = " | ".join(cells)
    return "\n".join(lines)


def write_release(root: Path, release: dict) -> list[str]:
    """받은 파일 · DATA_VERSION · 입력 목록을 쓴다. 바뀐 파일 목록"""
    received = {FILES[rel]: data for rel, data in release["files"].items()}
    outputs = dict(received)
    outputs[DATA_VERSION] = dumps(data_version(release)).encode("utf-8")
    outputs[INVENTORY] = inventory_text(root, received).encode("utf-8")
    outputs[INDEX] = index_text(root, received).encode("utf-8")
    changed = []
    for target, data in outputs.items():
        path = root / target
        if path.is_file() and path.read_bytes() == data:
            continue
        path.write_bytes(data)
        changed.append(target)
    return changed


def same_number(x: str, y: str) -> bool:
    try:
        return float(x) == float(y)
    except ValueError:
        return False


def tour_diff(old: bytes | None, new: bytes) -> list[str]:
    """장소 표가 무엇이 바뀌었는지(id 기준). 좌표는 값이 같고 표기만 다른 것을 따로 센다"""
    if old is None:
        return ["처음 받음"]
    a, b = table(old), table(new)
    if not a or a[0] != b[0]:
        return ["머리글이 바뀜"]
    cols = b[0]
    ra, rb = {r[0]: r for r in a[1:]}, {r[0]: r for r in b[1:]}
    out = []
    if set(ra) - set(rb):
        out.append(f"빠진 id {len(set(ra) - set(rb))}: {' '.join(sorted(set(ra) - set(rb))[:10])}")
    if set(rb) - set(ra):
        out.append(f"새 id {len(set(rb) - set(ra))}: {' '.join(sorted(set(rb) - set(ra))[:10])}")
    for j, col in enumerate(cols[1:], 1):
        values = spelling = 0
        for pid in ra.keys() & rb.keys():
            x, y = ra[pid][j], rb[pid][j]
            if x == y:
                continue
            if col in ("위도", "경도") and same_number(x, y):
                spelling += 1
            else:
                values += 1
        if values:
            out.append(f"{col} {values:,}행")
        if spelling:
            out.append(f"{col} 표기만 {spelling:,}행(값 같음)")
    common = [r[0] for r in a[1:] if r[0] in rb]
    if common != [r[0] for r in b[1:] if r[0] in ra]:
        out.append("행 순서가 바뀜")
    return out or ["바뀐 칸 없음"]


def pull(root: Path, folder: Path, ref: str) -> tuple[dict, list[str], list[str]]:
    """받아서 쓴다. (release, 바뀐 파일, 장소 표 변화)"""
    dv_path = root / DATA_VERSION
    prev = json.loads(dv_path.read_text(encoding="utf-8")) if dv_path.is_file() else None
    release = read_release(folder, ref)
    if not release["tag"] and prev and prev.get("commit") == release["commit"]:
        release["tag"] = prev.get("tag")
    problems = validate(release["files"])
    if problems:
        raise PullError("받은 장소 표가 분석이 읽는 꼴이 아닙니다(아무것도 쓰지 않음):\n  " + "\n  ".join(problems))
    tour_path = root / FILES[TOUR]
    old = tour_path.read_bytes() if tour_path.is_file() else None
    diff = tour_diff(old, release["files"][TOUR])
    return release, write_release(root, release), diff


def problems(root: Path = ROOT) -> list[str]:
    """받은 파일 · 입력 목록 · 입력 문서가 DATA_VERSION.json과 같은지. 다른 것 목록(git 없이 돈다)"""
    dv_path = root / DATA_VERSION
    if not dv_path.is_file():
        return [f"{DATA_VERSION}이 없습니다(python -m tools.pull_places --ref <태그|커밋>)"]
    dv = json.loads(dv_path.read_text(encoding="utf-8"))
    out = []
    if sorted(dv.get("files", {})) != sorted(FILES):
        out.append(f"{DATA_VERSION} files가 {sorted(FILES)}가 아닙니다")
        return out
    inv = {e["file"]: e for e in json.loads((root / INVENTORY).read_text(encoding="utf-8"))}
    index = (root / INDEX).read_text(encoding="utf-8")
    for rel, meta in dv["files"].items():
        target = meta["target"]
        if target != FILES[rel]:
            out.append(f"{rel}: target {target} ≠ {FILES[rel]}")
            continue
        path = root / target
        if not path.is_file():
            out.append(f"{target}이 없습니다")
            continue
        got = sha256(path.read_bytes())
        if got != meta["sha256"]:
            out.append(f"{target} sha256 {got[:12]}… ≠ DATA_VERSION {meta['sha256'][:12]}… "
                       "(받은 파일을 이 저장소에서 고치지 않는다. 고칠 것은 yuramit-data에서)")
        if target.endswith(".csv") and inv.get(target, {}).get("sha256") != meta["sha256"]:
            out.append(f"{INVENTORY} {target} sha256이 DATA_VERSION과 다릅니다")
        if f"| [{target}](../{target}) |" not in index or f"`{meta['sha256']}`" not in index:
            out.append(f"{INDEX} {target} 줄의 SHA256이 DATA_VERSION과 다릅니다")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ref", help="yuramit-data 태그(places-vYYYY.MM.DD) 또는 커밋. 없으면 DATA_VERSION.json의 커밋")
    ap.add_argument("--data", help="yuramit-data git 클론 폴더(기본: YURAMIT_DATA_DIR, ../yuramit-data)")
    ap.add_argument("--check", action="store_true", help="받은 파일 · 입력 목록이 DATA_VERSION.json과 같은지만 본다")
    a = ap.parse_args(argv)
    if a.check:
        bad = problems(ROOT)
        for line in bad:
            print(line, file=sys.stderr)
        print(f"DATA_VERSION과 다른 곳 {len(bad)}개" if bad else f"받은 장소 파일 {len(FILES)}개가 DATA_VERSION과 같다")
        return 1 if bad else 0
    dv_path = ROOT / DATA_VERSION
    ref = a.ref or (json.loads(dv_path.read_text(encoding="utf-8")).get("commit") if dv_path.is_file() else None)
    if not ref:
        print("받을 커밋이 없습니다. --ref <태그|커밋>을 주세요(DATA_VERSION.json이 아직 없다)", file=sys.stderr)
        return 2
    try:
        release, changed, diff = pull(ROOT, data_dir(a.data), ref)
    except PullError as e:
        print(e, file=sys.stderr)
        return 1
    c = release["manifest"].get("counts", {})
    print(f"yuramit-data {release['tag'] or '(태그 없음)'} {release['commit'][:12]} · "
          f"inputsSha {release['manifest']['inputsSha'][:12]} · 장소 {c.get('active')} · 합친 id {c.get('merged')} · "
          f"뺀 id {c.get('removed')} (원장 {c.get('total')})")
    print("  장소 표: " + " · ".join(diff))
    for f in changed:
        print(f"  받음 {f}")
    print("바뀐 파일이 있다. python -m unittest discover tools 뒤 verification/release_manifest.csv를 다시 만들어 함께 커밋한다"
          if changed else "바뀐 파일 없음")
    return 0


if __name__ == "__main__":
    sys.exit(main())
