# -*- coding: utf-8 -*-
"""장소 표 도구를 yuramit-data로 옮긴 뒤 남긴 안내(장소 정본 이관 7단계, 2026-12-02).

analysis/tour-places.csv · place_signgu.json · place_aliases.csv · place_tombstones.csv는 yuramit-data(장소 정본)가
만들고, 이 저장소는 `python -m tools.pull_places`로 받기만 한다. 아래 도구를 `python -m tools.<도구>`나
`python tools/<도구>.py`로 실행하면 이 안내만 내고 종료 코드 2로 멈춘다(장소 표를 읽지도 쓰지도 않는다). 함수는 tools/test_*.py가 고정 픽스처
(tools/fixtures/)로 계속 점검하고, 정리 단계(11단계)에서 도구 · 시험 · 픽스처를 함께 지운다.
"""
from __future__ import annotations

import sys

GUIDE = "yuramit-data docs/pipeline.md 「장소 정본 다루기」(https://github.com/OREUM-IT/yuramit-data)"
NOT_PORTED = ("관광정보 API로 후보를 모아 `pop<contentid>` · `odii<tid>` id로 넣는 도구는 아직 yuramit-data에 없다. "
              "옮길 때까지 이 경로로는 장소를 더하지 않는다(새 id 규칙은 yuramit-data가 정한다)")

# 도구 → yuramit-data에서 대신 하는 일
INSTEAD: dict[str, str] = {
    "add_manual_places": "수기 장소 표를 places/manual/에 두고 `make place-add CSV=<표> [APPLY=1]` → `make places`",
    "add_popular_places": "인기 관광지(집중률) 장소: " + NOT_PORTED,
    "add_odii_places": "오디 해설 관광지: " + NOT_PORTED,
    "add_related_places": "연관 관광지: " + NOT_PORTED,
    "apply_place_fixes": ("도시 · 좌표 · 이름 고침은 한 줄씩 `make place-fix ID=<id> FIELD=region|coord|name SET='{json}' "
                          "SOURCE=… EVIDENCE=…`, 유네스코 표시는 places/lists/unesco.csv, 공식 中文 · 日本語는 "
                          "places/details.jsonl → `make places`"),
    "apply_place_notes": "명단 문장은 places/lists/notes.csv에 더하고 `make places`",
    "clean_place_sources": "출처 문구는 places/details.jsonl(src)에서 고치고 `make places`",
    "merge_same_places": "`make place-merge KEEP=<id> DROP=<id> REASON=\"…\"` → `make places`",
    "verify_coords": ("좌표 대조 결과는 `make place-fix ID=<id> FIELD=coord SET='{\"lat\": …, \"lng\": …}' SOURCE=… "
                      "EVIDENCE=…`(기본 pending)로 고침 대기 행을 낸다. 불변식 · 병합 후보 점검은 `make place-audit`"),
}


def stop(tool: str) -> int:
    """tools/<tool>.py를 실행했을 때 낼 안내. 종료 코드 2"""
    print(f"tools/{tool}.py는 yuramit-data로 옮겼습니다(2026-12-02). 이 저장소에서는 장소 표를 만들거나 고치지 않습니다.\n"
          f"  yuramit-data에서: {INSTEAD[tool]}\n"
          f"  자세히: {GUIDE}\n"
          "  받기: python -m tools.pull_places --ref <태그|커밋>  (yuramit-data 클론은 --data 또는 ../yuramit-data)",
          file=sys.stderr)
    return 2
