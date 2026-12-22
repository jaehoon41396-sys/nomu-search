# nomu-search

노무 검색실: 노동위원회 판정, 노동관계법령, 노동이슈, 매뉴얼·질의회시를 검색하는 개인용 사이트입니다.

## 자료 폴더

화면은 `data/` 폴더의 파일을 읽습니다. 파일이 없는 메뉴에는 "아직 모은 자료가 없습니다"가 나옵니다. `.json.gz`(압축) 또는 `.json`을 씁니다.

| 파일 | 형식 |
|---|---|
| `data/cases` | `{"cases":[{"comm","caseNo","caseNm","date","result","sahang","yoji"}]}` |
| `data/laws` | `{"updated","laws":[{"name","enforced","articles":[{"no","title","text"}]}]}` |
| `data/issues` | `{"updated","items":[{"date","category","title","source","url","summary"}]}` |
| `data/guides` | `{"units":[{"doc","date","page","title","text"}]}` |

자료 수집 도구는 아직 없습니다.
