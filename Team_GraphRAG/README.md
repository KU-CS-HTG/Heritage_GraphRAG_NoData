# Team_GraphRAG — TTL(`gyeongju_heritage_schema.ttl`) 기준 GraphRAG 구현 폴더

루트의 `taegyu` 파이프라인(규칙 기반, LLM 없음, 검증 16/16)을 복사해 온 시작점입니다.
**아직 TTL에 맞춰 바뀌지 않았습니다.** 지금 이 폴더의 코드는 루트와 같은 결과를 냅니다(Site 43 · `PART_OF_SITE` 130).
TTL에 맞추는 수정은 이 폴더 안에서만 하고, 루트 파일은 건드리지 않습니다.

## 파일
| 파일 | 역할 |
|---|---|
| `gyeongju_heritage_schema.ttl` | 팀 합의 스키마(관계 19종). 구현 기준 |
| `heritage_preprocess.py` | `heritage_raw.json` → 노드·관계 CSV (규칙 기반) |
| `heritage_load.py` | CSV → Neo4j 적재(`--reset`은 `MP` 노드만 삭제, `--dry-run`은 예상 건수만) |
| `heritage_baseline.py` | 질문별 기준값 계산(`baseline_common.json`) |
| `heritage_verify.py` | 질문별 Cypher를 Neo4j에서 실행해 기준값과 대조 + 예문·그래프 확장 점검 |
| `heritage_graphrag_config.py` | 노트북 5단계 설정: `EXPAND_CYPHER` · `SCHEMA_NOTES` · `EXAMPLES` · `OUR_CQ` |
| `heritage_check_results.py` | 노트북 결과 JSON의 답을 기대 키워드와 대조 |
| `heritage_ontology.ttl` · `heritage_schema_check.py` · `kg_helpers.py` | 현재(루트) 온톨로지와 점검 도구. TTL 전환 때 `gyeongju_heritage_schema.ttl` 기준으로 교체 |
| `heritage_schema.cypher` | 제약·인덱스·CSV→관계 매핑 기록 |
| `미니프로젝트_스타터_수정본.ipynb` | 스타터 노트북 사본(결과 비움). 실행 결과는 커밋하지 않는다 |

## 실행 순서
```bash
python heritage_preprocess.py _data/heritage_raw.json out
python heritage_schema_check.py out
python heritage_baseline.py out _data/heritage_raw.json
python heritage_load.py out --reset        # .env의 NEO4J_URI·NEO4J_PASSWORD 필요
python heritage_verify.py out
```
`_data/`·`out/`·`.env`·결과 폴더는 저장소에 올리지 않습니다.

## TTL로 바꿀 때 할 일 (현재 코드와 TTL의 차이)
- **속성 이름:** TTL은 `name`·`lat`·`lon`·`body`·`eraRaw`·`eraBasis`·`madeYear`·`path`·`level`. 현재는 `site_name`·`latitude`·`longitude`·`overview`·`era_raw`·`era_basis`·`gcode_name` 등. `madeYear`·`displayName`·`aliases`·`path`는 현재 없음.
- **새 관계:** `REPRESENTS_SITE`(CSV의 `heritage_site.site_role`=대표를 사용), `EXCAVATED_FROM`, `FOUND_IN`, `RELIC_OF`, `RESIDENCE_OF`.
- **빠지는 관계:** `MENTIONS_PERSON`(TTL에 없음). 이 관계로만 잡히던 유산은 `body CONTAINS`로 보강(예: C04).
- **`REIGN_CONTEXT` 확대(D5)·`FOUNDED_BY`/`COMPLETED_BY` 사찰 단위 확대:** 투표 결과에 따름.
- **Cypher:** `heritage_verify.py`의 `Q`와 `SCHEMA_NOTES`/`EXAMPLES`를 TTL 이름에 맞춰 다시 쓴다. Q04는 감은사지가 `REPRESENTS_SITE`로 Site에 올라간다는 점에 주의.
- **규칙:** 숨은 질문(12/18 오전)을 받은 뒤에는 설계·적재·예문을 바꾸지 않는다. 임베딩 BAAI/bge-m3, 검색 k=4, LLM temperature 0은 고정.
