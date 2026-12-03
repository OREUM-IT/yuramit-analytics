# 장소 도구 시험용 고정 픽스처

`tools/test_*.py`가 옛 장소 표 도구(`add_*` · `apply_*` · `merge_same_places` · `clean_place_sources` · `verify_coords`)를
점검할 때 쓰는 장소 표입니다. 2026-12-02 장소 정본 이관 7단계에서 만들었습니다.

`analysis/`의 장소 표(`tour-places.csv` · `place_signgu.json` · `place_aliases.csv` · `place_tombstones.csv`)는 이제
yuramit-data에서 `python -m tools.pull_places`로 받습니다. 받을 때마다 좌표 · 분류 · 행 순서가 바뀔 수 있어서, 실제 표를
복사해 쓰던 시험이 장소 표 변경 때문에 깨지지 않도록 1단계(PR #31) 표를 그대로 떼어 두었습니다. 도구는 더 이상
장소 표를 쓰지 않으므로(실행하면 안내만 내고 멈춤) 이 파일도 고치지 않습니다.

| 파일 | 원본 | 행 수 | SHA256 |
|---|---|---:|---|
| `tour-places.csv` | 1단계 `analysis/tour-places.csv` | 4,855 | `b29dd6f8d835ca3fd8990ecf6d2ec85c832467a29eb32b3fb96b0d388da66c12` |
| `place_signgu.json` | 1단계 `analysis/place_signgu.json` | 4,855 | `0687c30c3650a788443767dba5c5d4db473de9a1fd4a0cd3bf60425b9150f3c2` |
| `place_aliases.csv` | 1단계 `analysis/place_aliases.csv` | 90 | `da6d1c3343c559fc26cb4fecc19d9e80d6a83a4d091b1377b84a0f3282387aeb` |
| `place_tombstones.csv` | 1단계 `analysis/place_tombstones.csv` | 42 | `e71ed5067a60e2821d0afc3e698f41289e5d5799c604f6de3ca2b1c75f3b9463` |

1단계는 PR #31 브랜치(`claude/trusting-gauss-rdxt77`) 9cc34db입니다. 네 파일은 그 커밋의 파일과 바이트까지 같습니다
(git이 같은 blob으로 저장해 저장소 크기는 늘지 않습니다). 저장소 뿌리의 `.gitattributes`가 이 폴더의 줄바꿈 변환을
끄므로 `core.autocrlf=true`로 받아도 바이트가 그대로입니다. 받은 정본 표가 `analysis/DATA_VERSION.json`과 같은지는
`tools/test_pull_places.py`가 봅니다. 정리 단계(11단계)에서 옛 도구 · 시험과 함께 지웁니다.
