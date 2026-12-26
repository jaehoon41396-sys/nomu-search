# nomu-search

노무 검색실: 노동위원회 판정, 노동관계법령, 노동이슈, 매뉴얼·질의회시를 검색하는 개인용 사이트입니다.

## 자료 폴더

화면은 `data/` 폴더의 파일을 읽습니다. 파일이 없는 메뉴에는 "아직 모은 자료가 없습니다"가 나옵니다. `.json.gz`(압축) 또는 `.json`을 씁니다.

| 파일 | 형식 |
|---|---|
| `data/cases/index.json`, `data/cases/YYYY-MM.json.gz` | 판정월별 파일. `{"cases":[{"comm","caseNo","caseNm","date","result","sahang","yoji","k"}]}` |
| `data/laws/index.json`, `data/laws/<법령ID>.json.gz` | 목록과 법령별 본문. `{"articles":[{"no","title","text","chapter"}],"tables":[]}` (`tools/laws.py`, law.go.kr) |
| `data/interps/index.json`, `data/interps/YYYY.json.gz` | 고용노동부 행정해석 (`tools/interps.py`: law.go.kr 중앙부처 1차 해석, moel.go.kr 질의회신). labor.moel.go.kr `/cmmt/`는 robots.txt 금지라 받지 않음 |
| `data/issues` | `{"updated","items":[{"date","category","title","source","url","summary"}]}` |
| `data/guides/index.json`, `data/guides/<파일ID>.json.gz` | `tools/guides_folder.txt`에 적은 드라이브 공개 폴더의 PDF·HWP·HWPX·DOCX·PPTX·XLSX·TXT 본문 (`tools/guides.py`) |
| `data/safety/…` | `tools/safety_folder.txt` 폴더, 형식은 위와 같음 |

## 판정 자료 수집

`tools/collect.py`를 GitHub Actions(`.github/workflows/collect.yml`)가 매일 한국시간 새벽 1시~4시 사이에 실행합니다.

- 최근 3개월(일요일은 6개월)에서 새로 올라온 사건을 먼저 받습니다(판정일보다 늦게 게시되는 사건이 있어 범위를 넓게 잡았습니다).
- 남는 시간에는 과거 자료를 한 달씩 거슬러 받습니다.
- 요청은 한 번에 하나씩, 간격을 두고 보냅니다.
- 출처: 중앙노동위원회(nlrc.go.kr). 판정 내용은 고치지 않고 옮깁니다.

## 갱신 시간

| 자료 | 실행 파일 | 시간 (한국시간) |
|---|---|---|
| 판정 | `collect.yml` | 매일 01:00~03:55 |
| 노동이슈 | `issues.yml` | 매일 01:00~03:55 |
| 법령, 행정해석 | `daily.yml` | 매일 01:00~03:55 |
| 매뉴얼·질의회시, 산업안전 관련 | `guides.yml` | 30분마다 드라이브 폴더를 확인해, 바뀐 것이 있을 때만 반영 |

## 노동이슈 출처

`tools/issues.py`: 고용노동부 보도자료, 매일노동뉴스·참여와혁신·노동과세계(RSS), 월간 노동법률(첫 화면). 제목과 링크만 담습니다. 네이버 뉴스는 robots.txt가 자동 수집을 금지해 제외했습니다.
