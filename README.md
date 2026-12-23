# nomu-search

노무 검색실: 노동위원회 판정, 노동관계법령, 노동이슈, 매뉴얼·질의회시를 검색하는 개인용 사이트입니다.

## 자료 폴더

화면은 `data/` 폴더의 파일을 읽습니다. 파일이 없는 메뉴에는 "아직 모은 자료가 없습니다"가 나옵니다. `.json.gz`(압축) 또는 `.json`을 씁니다.

| 파일 | 형식 |
|---|---|
| `data/cases/index.json`, `data/cases/YYYY-MM.json.gz` | 판정월별 파일. `{"cases":[{"comm","caseNo","caseNm","date","result","sahang","yoji","k"}]}` |
| `data/laws` | `{"updated","laws":[{"name","enforced","articles":[{"no","title","text"}]}]}` |
| `data/issues` | `{"updated","items":[{"date","category","title","source","url","summary"}]}` |
| `data/guides` | `{"units":[{"doc","date","page","title","text"}]}` |

## 판정 자료 수집

`tools/collect.py`를 GitHub Actions(`.github/workflows/collect.yml`)가 매일 한국시간 새벽 1시~4시 사이에 실행합니다.

- 최근 3개월(일요일은 6개월)에서 새로 올라온 사건을 먼저 받습니다(판정일보다 늦게 게시되는 사건이 있어 범위를 넓게 잡았습니다).
- 남는 시간에는 과거 자료를 한 달씩 거슬러 받습니다.
- 요청은 한 번에 하나씩, 간격을 두고 보냅니다.
- 출처: 중앙노동위원회(nlrc.go.kr). 판정 내용은 고치지 않고 옮깁니다.

법령·노동이슈·매뉴얼 수집 도구는 아직 없습니다.
