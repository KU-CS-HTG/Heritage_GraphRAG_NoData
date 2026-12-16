# 구현 계획 — 공통 질문 5개에 답하기

스타터에 설계를 맞추지 않고, **공통 질문 5개(C01~C05)와 우리 역량 질문 5개(CQ1~5)에 답하는 것**을 기준으로 한다.
다만 스타터의 고정 셀이 `MP` 라벨과 유산 `id` 프로퍼티를 전제로 하므로 이 둘만 맞춘다(나머지 이름은 우리 설계 유지).

## 공통 질문과 필요한 것

| 질문 | 필요한 것 | 상태 |
|---|---|---|
| C01 불교 유산(사찰 건축·불상·불화·불교 공예) 건수와 종목별 개수 | 원본 분류 2·3단(`Heritage.bcode_name`·`mcode_name`) + 종목(`Designation`) | 유형 이름 낱말로는 120건(16건 누락). 원본 분류 기준 136건: `bcode_name IN ['불교조각','불교회화','불교공예'] OR (bcode_name='종교신앙' AND mcode_name='불교')` |
| C02 불국사가 소유하거나 관리하는 국보 | 소유자·관리자(`OWNED_BY`·`MANAGED_BY`) + 종목 | 1단계에서 소유자 추가함 |
| C03 첨성대에서 직선 500m 이내 유산 | 좌표(`latitude`·`longitude`) | 1단계에서 좌표 추가함 |
| C04 김유신 관련 유산과 종목 | `MENTIONS_PERSON` + 종목 | 인물 사전에 이미 있음 |
| C05 시대를 아는 유산 중 최다 시대와 그 시대의 주된 유형 | `Era` 집계 + `HeritageType` 집계(2단계 질의) | 가능하나 어려움 |

## 단계

1. **스키마 보강** ✅ — 소유자(`OWNED_BY`, 관리기관과 같은 `Organization` 노드로 합침), 좌표(`latitude`·`longitude`) 추가. 클래스는 8개 그대로.
2. **로컬에서 기준값 계산** — `heritage_baseline.py`가 `out/*.csv`로 C01~C05의 정답 후보를 pandas로 센다(Neo4j 결과와 맞춰 볼 기준).
3. **Neo4j 적재** — `heritage_load.py`가 `out/*.csv` → Neo4j. `MP` 라벨과 유산 `id` 프로퍼티(원본 `id`)를 붙이고, 적재 뒤 노드·관계 수를 CSV 줄 수와 자동 대조한다(`--dry-run`으로 기대 수만 먼저 볼 수 있고, `--reset`으로 우리 조 노드만 지우고 다시 적재). 로컬 Neo4j에서 실행해 확인하는 단계가 남아 있다.
4. **질문별 Cypher 검증** — `heritage_verify.py`가 공통 질문 C01~C05와 역량 질문 CQ1~5의 Cypher(우리 노드만 잡도록 `:MP`)를 Neo4j에서 실행해 2단계 기준값(`baseline_common.json`, README 3장)과 자동으로 대조한다. 이 질의가 5단계 예문·노트의 '정답 Cypher'가 된다. C05는 시대별 개수 → 1위 시대의 유형별 개수 2단계 질의.
5. **GraphRAG 조정(Text2Cypher 노트·예문, 그래프 확장)** — 세 가지를 `heritage_graphrag_config.py` 한 파일에 둔다(`EXPAND_CYPHER`, `SCHEMA_NOTES`, `EXAMPLES`). 노트북 5-2·5-3 셀에서 `from heritage_graphrag_config import …`로 가져다 쓰고, `heritage_verify.py`가 예문·확장 질의가 도는지 확인한다. `SCHEMA_NOTES`에 불교 유형 목록·시대 이름·"시대 관계 없는 유산 114건"·거리 계산 방법을 적고, 예문(공통·역량 질문이 아닌 질문으로 3개까지)을 쓰고, `EXPAND_CYPHER`를 우리 프로퍼티 이름(`person_name` 등)에 맞게 고친다. 벡터 검색과 답 생성은 스타터 고정 부분을 그대로 쓴다.
6. **결과 비교와 보완** — 노트북으로 공통 5개·역량 5개를 실행해 3~4단계 기준값과 비교. 틀리면 노트·예문부터 고치고, 그래도 안 되면 스키마로 돌아간다. 숨은 질문을 받은 뒤에는 설계·적재·예문을 바꾸지 않는다.


## 변경 이력 — 역량 질문 개정 (12/16)

역량 질문 5개를 새 문장으로 바꾸면서 다음을 더했다. 공통 질문 C01~C05는 그대로다.

| 바꾼 것 | 이유(질문) |
|---|---|
| `EVENT_PERSON {event_name, role_est, evidence}` — `Heritage → Person` | Q01 인물마다 관련 유산·종목 |
| `MENTIONS_PERSON.role_type`(build/tomb/mention) + `in_reign` | Q05 선덕여왕 재위기에 건립·창건·완성된 유산 |
| Site `미추왕릉 지구`(설명문 "○○왕릉 지구" + 황남대총 상위 유적) | Q02 출토지 3곳 |
| 검증 질의·기준값(`heritage_verify.py`, `heritage_baseline.py`의 `CQ`), `SCHEMA_NOTES`·예문·`OUR_CQ`(`heritage_graphrag_config.py`) | Q01~Q05 전부 |

## 변경 이력 — 관계 전면 개편 (12/16, 위 개정을 대체)

위 표의 `EVENT_PERSON`·`role_type`·`in_reign`은 제거됐다. 대신 `COMMEMORATES`·`TOMB_OF`·`FOUNDED_BY`·`COMPLETED_BY`·`REIGN_CONTEXT`(Heritage·Site)·`POSTHUMOUS_CONTEXT`·`PARTICIPATED_IN`을 두고, `MENTIONS_HERITAGE`도 뺐다. 관계는 15개, 사건은 5개. 자세한 건수는 `docs/team_briefing.md` 끝의 표.
