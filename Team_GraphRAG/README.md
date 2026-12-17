# Team_GraphRAG — TTL(`gyeongju_heritage_schema.ttl`) 기준 GraphRAG 구현 폴더

루트의 `taegyu` 규칙 기반 파이프라인(LLM 없음)을 **TTL의 노드 속성 이름과 관계 19종**에 맞춰 고친 것입니다.
루트 파일은 바뀌지 않았고, 이 폴더만 TTL 기준입니다. `ttl_check.py`가 TTL과 적재 코드가 맞는지 확인합니다.

## 파일
| 파일 | 역할 |
|---|---|
| `gyeongju_heritage_schema.ttl` | 팀 합의 스키마(관계 19종). 구현 기준 |
| `heritage_preprocess.py` | `heritage_raw.json` → TTL 이름의 노드·관계 CSV (규칙 기반) |
| `heritage_load.py` | CSV → Neo4j 적재(`--reset`은 `MP` 노드만 삭제, `--dry-run`은 예상 건수만) |
| `ttl_check.py` | TTL ↔ 적재 코드·CSV 열 점검(노드 속성, 관계 19종의 출발·도착·속성) |
| `heritage_baseline.py` | 질문별 기준값 계산(`baseline_common.json`) |
| `heritage_verify.py` | 질문별 Cypher(TTL 이름)를 Neo4j에서 실행해 기준값과 대조 + 예문·그래프 확장 점검 |
| `heritage_graphrag_config.py` | 노트북 5단계 설정: `EXPAND_CYPHER` · `SCHEMA_NOTES` · `EXAMPLES` · `OUR_CQ` (TTL 기준으로 다시 씀) |
| `heritage_check_results.py` | 노트북 결과 JSON의 답을 기대 키워드와 대조 |

## 실행 순서
```bash
python heritage_preprocess.py _data/heritage_raw.json out
python ttl_check.py out
python heritage_baseline.py out _data/heritage_raw.json
python heritage_load.py out --reset        # .env의 NEO4J_URI·NEO4J_PASSWORD 필요
python heritage_verify.py out
```
`_data/`·`out/`·`.env`·결과 폴더는 저장소에 올리지 않습니다. 스타터 노트북 사본은 `.gitignore`에 걸려 있어 이 폴더에 없습니다(루트의 노트북을 쓰고, 5-2·5-3 셀은 `heritage_graphrag_config.py` 값으로 바꿉니다).

## 루트(옛 설계)에서 바뀐 점
| 항목 | TTL 기준 |
|---|---|
| 노드 속성 이름 | 모든 라벨 `name`, Heritage `lat`·`lon`·`body`·`eraRaw`·`eraBasis`·`madeYear`·`displayName`·`aliases`, Person `reignStart`·`reignEnd` |
| Heritage 키 | `id`(원본 id). TTL에 없는 `no`(목록 번호)만 확장 속성으로 남김 |
| HeritageType | 유산이 붙은 분류만 노드(91개), `path`(1~4단을 `>`로 이음)·`name`(가장 깊은 단). `level`·`gcode_name`·`bcode_name`·`mcode_name`은 없음 — 분류는 `path STARTS WITH`로 거른다 |
| Era | `삼국`·`신라`·`통일신라`·`고려`·`조선`·`근대`(‘시대’ 없음) |
| `MENTIONS_PERSON` | **없음**. 설명문에 이름만 나오는 유산은 전용 관계 또는 `body CONTAINS`로 찾는다(C04) |
| 새 관계 | `REPRESENTS_SITE`(21) · `EXCAVATED_FROM`(28) · `FOUND_IN`(2) · `RELIC_OF`(1) · `RESIDENCE_OF`(3) |
| 장소 관계 | 한 (유산, 장소)에 하나만: 이름이 곧 장소면 `REPRESENTS_SITE`, 무덤·지구·월지 출토 유물이면 `EXCAVATED_FROM`, 그 밖은 `PART_OF_SITE`(81). `rule` 속성은 없앰 |
| 그 밖의 관계 | `COMMEMORATES` 17 · `TOMB_OF` 30 · `FOUNDED_BY` 5 · `COMPLETED_BY` 3 · `REIGN_CONTEXT` 17(kind 창건 12·건립 2·완성 1·사건 2) · `POSTHUMOUS_CONTEXT` 2 · `PARTICIPATED_IN` 14 · `RELATED_EVENT` 16 |

## 판단한 것 (팀 확인 필요)
- **`displayName`**: TTL이 뜻을 정하지 않아 '앞의 `경주 `를 뺀 이름'으로 해석했다. **`aliases`**: 한자 명칭(`ccbaMnm2`).
- **`madeYear`**: 시대 원문(`ccceName`)에 연도가 **하나만** 분명히 적힌 43건에만 값이 있다(세기·범위·연도 둘 이상은 비움). `8세기`처럼 세기만 있는 유산은 `eraRaw CONTAINS '8세기'`로 푼다.
- **`reignStart`·`reignEnd`**: 삼국사기 기준 일반 지식(설명문에서 뽑은 값이 아님). `REIGN_CONTEXT`는 선덕여왕만 연결(D5 투표 결과에 따라 `REIGNS` 확대).
- **사람이 확인한 인물-유산 관계(`REL_CONFIRMED`)**: 월암종택→김호·충의당→최진립·재매정→김유신 `RESIDENCE_OF`, 최진립전적및유품→최진립 `RELIC_OF`, 육의당→최계종 `FOUNDED_BY`(TTL에 '별장' 관계가 없어 건립으로 둠). 근거 문장은 설명문에서 가져오고 못 찾으면 전처리가 멈춘다.
- **`EXCAVATED_FROM`은 지금 28건**(천마총 10·금관총 2·황남대총 6·미추왕릉 지구 8·동궁과 월지 2). 설명문이 "미추왕릉에서 발견"이라고만 쓴 유물(황남동 금제 드리개 등)은 연결하지 않았다(Q02 범위는 A2 투표).
- **`FOUND_IN`은 2건**(감은사지 서 삼층석탑 사리장엄구→동·서 삼층석탑, 불국사 삼층석탑 사리장엄구→삼층석탑).
- **`REIGN_CONTEXT`의 `kind`에 `완성`을 추가했다**(TTL의 `gh:kind` 설명도 고침 — 팀 확인 필요). 완성·완공 표현이 재위기 안의 연도와 함께 있을 때만 만들고(현재 황룡사지 645년 1행), 건립 행은 그대로 둔다.
- **Site 43개**(`SITE_EXTRA` 사전 13곳 포함). 대표/일부 규칙은 `site_role()`.

## 확인한 것과 못 한 것
- 확인함: 전처리 실행, `ttl_check.py`(TTL의 노드 속성·관계 19종 모두 일치), 적재 예상 건수(`--dry-run`), 기준값(C01 136 · C02 8 · C03 12 · C04 8 · Q02 20 · Q03 25 · Q04 감은사/석탑 343/유물 473 · Q05 11 + 절 3).
- **못 함: Neo4j 적재와 `heritage_verify.py` 실행.** 새 Cypher는 아직 한 번도 돌려 보지 않았다.
- 규칙: 숨은 질문(12/18 오전)을 받은 뒤에는 설계·적재·예문을 바꾸지 않는다. 임베딩 BAAI/bge-m3, 검색 k=4, LLM temperature 0은 고정.
