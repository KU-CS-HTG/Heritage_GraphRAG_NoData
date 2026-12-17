# taegyu 브랜치 구현 설명 — main과 무엇이 다르고, 어떤 결과를 냈나 (12/15 기준)

팀원에게 "나는 이렇게 구현했고, 이런 결과를 냈다"를 설명하기 위한 문서입니다. 숫자는 로컬 Neo4j에서 실제로 실행한 결과를 기준으로 썼습니다.

---

## 1. 한 장 요약

| 항목 | 내용 |
|---|---|
| 한 일 | 팀 회의 결정(Chunk·Activity 제외)을 반영하고, 스타터의 **공통 질문 5개**와 **우리 역량 질문 5개**에 모두 답하도록 스키마·적재·질의를 만들었다 |
| 스키마 | 클래스 8개, 관계 15개 (main 시점: 관계 8개). 12/16 관계 전면 개편으로 인물 관계를 `COMMEMORATES`·`TOMB_OF`·`FOUNDED_BY`·`COMPLETED_BY`·`REIGN_CONTEXT`·`POSTHUMOUS_CONTEXT`·`PARTICIPATED_IN` 등으로 나누고 `MENTIONS_HERITAGE`·`EVENT_PERSON`·`role_type`·`in_reign`을 뺐다(아래 5장 이전 결과는 개편 전 기준, 재적재·재검증 필요) |
| 그래프 규모 | 노드 650 · 관계 2,109 (모든 노드에 `MP` 라벨) |
| 결과 | **10개 질문 모두 기준값과 일치** (아래 5장). 단 C05는 LLM이 만든 질의에 흠이 있어 건수 하나가 다름 |
| 검증 방법 | 질문마다 정답 Cypher와 기준값(pandas로 센 값)을 만들어 `heritage_verify.py`로 자동 대조 |

---

## 2. main과 taegyu의 차이

main에는 PR #1(Chunk·Activity를 클래스에서 제외, `RELATED_EVENT`로 대체)까지만 들어 있습니다.
**taegyu에는 그 위에 커밋 12개**가 더 있고, 크게 네 묶음입니다.

| 묶음 | 무엇을 | 왜 |
|---|---|---|
| ① 스키마 보강 | 소유자(`OWNED_BY`), 좌표(`latitude`·`longitude`), 분류 2·3단(`bcode_name`·`mcode_name`) 추가 | 공통 질문 C01~C03이 기존 스키마로는 풀리지 않았다 |
| ② 적재 | `heritage_load.py`: 전처리 CSV → Neo4j (`MP` 라벨, 유산 키 `id`) | 아직 한 번도 적재하지 않았었다 |
| ③ 검증 | `heritage_baseline.py`(기준값 계산), `heritage_verify.py`(Cypher 실행·자동 대조) | "맞게 나오는가"를 눈이 아니라 스크립트로 확인하려고 |
| ④ GraphRAG 조정 | `heritage_graphrag_config.py`: Text2Cypher 보충 설명·예문·그래프 확장·역량 질문 | LLM이 우리 그래프에 맞는 Cypher를 만들게 하려고 |

변경된 파일 (`git diff main taegyu`):

| 파일 | 변화 |
|---|---|
| `heritage_preprocess.py` | 소유자·좌표·분류 2·3단 추출 추가, `heritage_owner.csv` 생성 (CSV 12종 → 13종) |
| `heritage_ontology.ttl` | `ownedBy`, `latitude`, `longitude`, `bcodeName`, `mcodeName` 추가 (관계 9, 값 24) |
| `heritage_schema.cypher` | 제약·인덱스·매핑을 적재 방식에 맞춤 (설계 기록용) |
| `heritage_schema_check.py` | 공통 질문 C01~C03 필요 이름 점검 추가 |
| `heritage_load.py` (신규) | Neo4j 적재, 적재 후 노드·관계 수를 CSV와 자동 대조 |
| `heritage_baseline.py` (신규) | 공통 질문 C01~C05 기준값 계산, 의심되는 부분을 `[확인]`으로 출력 |
| `heritage_verify.py` (신규) | 공통·역량 질문 Cypher 실행 → 기준값 대조 |
| `heritage_graphrag_config.py` (신규) | 5단계 조정 값 한 곳에 모음 |
| `docs/*.md`, `README.md` | 구조도(Mermaid), 구현 계획, 변경 내용 반영 |

---

## 3. 전체 흐름

```mermaid
flowchart LR
    A["_data/heritage_raw.json<br/>(로컬에만 있음)"] -->|heritage_preprocess.py| B["out/*.csv 13종"]
    B -->|heritage_load.py| C[("Neo4j<br/>모든 노드 :MP")]
    B -->|heritage_baseline.py| D["기준값<br/>baseline_common.json"]
    C -->|heritage_verify.py| E{"기준값과<br/>일치?"}
    D --> E
    C --> F["스타터 노트북 GraphRAG"]
    G["heritage_graphrag_config.py<br/>노트·예문·확장 질의"] --> F
    F --> H["결과/1조_common.json<br/>결과/1조_cq.json"]
```

노트북 안에서 질문 하나는 세 길을 함께 탑니다. (스타터 고정 흐름)
1. **Text2Cypher** — LLM이 우리 스키마를 보고 Cypher를 만들어 실행(정확한 숫자·목록은 여기서 나옴)
2. **벡터 검색** — 제공된 청크·임베딩에서 k=4, 청크의 `heritage_id`로 그래프에 연결
3. **그래프 확장** — 검색된 유산에서 이웃을 가져옴(`EXPAND_CYPHER`)

답 생성기는 Cypher 결과를 우선 근거로 씁니다. 그래서 **우리가 한 일의 핵심은 "LLM이 맞는 Cypher를 만들 수 있는 그래프와 설명"을 준비한 것**입니다.

---

## 4. 스키마 — 무엇이 어떻게 바뀌었나

### 현재 구조

```mermaid
flowchart LR
    H[Heritage 문화유산]
    H -->|HAS_DESIGNATION| D[Designation 종목]
    H -->|OF_TYPE| T[HeritageType 유형]
    H -->|MANAGED_BY| O[Organization 기관]
    H -->|OWNED_BY| O
    H -->|FROM_ERA| E[Era 시대]
    H -->|PART_OF_SITE| S[Site 유적]
    H -->|"MENTIONS_PERSON<br/>role, role_est"| P[Person 인물]
    H -->|COMMEMORATES| P
    H -->|TOMB_OF| P
    H -->|FOUNDED_BY| P
    H -->|COMPLETED_BY| P
    H -->|"REIGN_CONTEXT<br/>kind, year"| P
    S -->|REIGN_CONTEXT| P
    H -->|POSTHUMOUS_CONTEXT| P
    P -->|"PARTICIPATED_IN<br/>role, area"| V[Event 사건]
    H -->|RELATED_EVENT| V
```

### 공통 질문 때문에 더한 것 (taegyu에서)

| 추가 | 어떤 질문 때문에 | 담은 방식 |
|---|---|---|
| 소유자 `ccbaPoss` | C02 "불국사가 **소유하거나** 관리하는 국보" | 관리기관과 **같은 `Organization` 노드**로 합치고 `OWNED_BY` 관계. 석굴암 석굴은 관리만 불국사, 사리장엄구는 소유만 불국사라 두 관계의 합집합이 필요 |
| 좌표 | C03 "첨성대에서 직선 500m" | `latitude`·`longitude`와 적재 때 만든 `location`(point), `point.distance()`로 계산 |
| 분류 2·3단 | C01 "불교 관련 유산(사찰 건축·불상·불화·불교 공예)" | 유형 노드는 4단 이름만 남겨 상위 분류가 사라졌다. 원본 값을 `Heritage.bcode_name`·`mcode_name`으로 따로 둠 |

C01은 유형 이름의 낱말(탑·불상 …)로 판정하면 **120건**, 원본 분류(`종교신앙>불교`, `불교조각`, `불교회화`, `불교공예`)로 판정하면 **136건**으로 16건 차이가 났습니다. `기타`처럼 이름만으로는 불교인지 알 수 없는 유형 때문입니다. 원본 분류 기준이 질문의 네 분류와 같은 모양이라 136건을 정답으로 보았습니다.

### 그래프 밖에 둔 것

설명문 조각(Chunk)과 임베딩은 그래프에 넣지 않았습니다. 제공된 파일로 그래프 밖에서 검색하고(k=4), 청크의 `heritage_id`가 그래프의 `Heritage.id`와 같다는 점으로만 잇습니다.

---

## 5. 결과

### 공통 질문 5개

| id | 유형 | 기준값 | 시스템 답 | 판정 |
|---|---|---|---|---|
| C01 | 집계 | 136건 (보물 55·시도유형 29·문화유산자료 22·국보 17·사적 13) | 136건, 종목별 동일 | ✅ |
| C02 | 다중 홉 | 국보 8건 | 8건 (다보탑·삼층석탑·청운교백운교·연화교칠보교·금동비로자나불·금동아미타불·석굴암 석굴·사리장엄구) | ✅ |
| C03 | 다중 홉(공간) | 12건 (최부자댁 493m까지) | 12건, 거리 동일(Neo4j가 1m 안팎 다르게 반올림) | ✅ |
| C04 | 다중 홉(글) | 8건 (사적 6·보물 1·시도기념물 1) | 8건, 종목 동일 | ✅ |
| C05 | 전역 | 통일신라시대 102건, 최다 유형 탑 26건 | 통일신라시대, 탑 26건 — 단 **불상이 14건으로 나와 기준(15건)과 1건 다름** | ⚠️ 일부 |

### 우리 역량 질문 5개

| id | 유형 | 기준값 | 시스템 답 | 판정 |
|---|---|---|---|---|
| Q01 | 다중 홉 | 의병 유산 8건 | 8건 (두산서당·단계서당·삼괴정 등) | ✅ (2번째 시도에 성공) |
| Q02 | 집계 | 천마총 10·금관총 2, 유형별 분포 | 동일 | ✅ |
| Q03 | 집계 | 102건: 보물 43·사적 34·국보 18·시도유형 5·문화유산자료 2 | 동일 | ✅ |
| Q04 | 다중 홉 | 감은사 → 사리장엄구 → 국립경주박물관 | 동일 | ✅ (과정은 아래 한계 참고) |
| Q05 | 국소 사실 | 선덕여왕 유산 20건, 역할 분포 | 20건, 역할 동일 | ✅ (2번째 시도에 성공) |

---

## 6. 알려진 한계 — 솔직하게

1. **C05의 Cypher에 LLM이 `h.name CONTAINS '경주'`를 임의로 붙였다.** 질문이 "경주 유산 가운데…"로 시작해서 생긴 일로 보인다. 이름에 "경주"가 없는 유산(안압지 출토 금동판 불상 등)이 빠져 불상이 14건이 됐을 가능성이 크다. 최다 시대(통일신라)와 최다 유형(탑 26건)은 영향이 없었다. → `SCHEMA_NOTES`에 "모든 유산이 경주 유산이므로 이름의 '경주'로 거르지 않는다"를 **추가했다(재실행 검증 전)**. 노트에 넣은 뒤 질문 10개를 다시 돌려 기준값과 같은지 확인해야 한다.
2. **Q04는 답은 맞지만 Cypher가 정답 경로를 쓰지 않았다.** (개편 전 기준) 정답 경로는 `석탑 ← MENTIONS_HERITAGE ← 사리장엄구`였다. 개편 후에는 같은 Site의 유물(`PART_OF_SITE` + 유물)이 정식 경로다. 당시 LLM은 같은 사찰 소속 유산을 폭넓게 가져왔다(3행). 숨은 질문에서 같은 방식이 틀릴 수 있다.
3. **Q01·Q05는 첫 시도에서 Cypher 검증(EXPLAIN)에 걸려 두 번째에 성공했다.** 최대 3번까지 재시도하는 구조라 현재는 통과하지만 안정적이라고 보기는 어렵다.
4. **C03: 좌표가 없는 유산 63건은 거리 계산이 안 된다.** 대부분 박물관 소장 유물·문서이고, 동부동 소재 3건(경주부 관아건물·산구의원·동부동은행나무)은 실제 거리를 확인하지 못했다. 좌표가 없는 유산은 출제 쪽에서도 계산하지 못했을 가능성이 높아 12건을 정답으로 봤다.
5. **인물·역할은 사전과 낱말 규칙이라 틀릴 수 있다.** 인물 사전은 72명뿐이다. 박의장(경주판관)이 '의병'으로 붙는 알려진 오류가 있다. 설명문에서 추정한 값은 `_est`와 근거 문장(`evidence`)을 함께 둔다.
6. **소유자 이름이 가려진 값(`이***`)은 한 노드로 합쳐져 있다.** 관리기관에서 이미 있던 현상이고 이번 질문에는 영향이 없다.

---

## 7. 팀에서 정해야 할 것

| # | 결정할 것 | 지금 상태 |
|---|---|---|
| 1 | **시대 "연대 추정" 15건을 유지할지** | 유지 중. CQ3는 102건, 롤백하면 99건 (코드 `--no-infer-era`로 되돌림) |
| 2 | **CQ5(선덕여왕)에 진덕여왕릉·보리사마애석불을 포함할지** | 둘 다 포함(20건). 역할이 '언급'뿐이다 |
| 3 | **C01에서 `귀부이수` 3건(비석 받침)과 불국사 연화교·청운교를 어떻게 볼지** | 귀부이수는 원본 분류가 `불교조각`이라 포함, 다리는 `교통` 분류라 제외 |
| 4 | **SCHEMA_NOTES에 '경주' 필터 금지 문구** | 넣었다(위 한계 1). 질문 10개 재실행으로 확인 필요 |
| 5 | **Q04 정답 경로를 예문 힌트로 더 알려줄지** | 예문은 공통·역량 질문과 달라야 해서 직접 알려 주진 못한다. 노트 문구로만 보강 가능 |
| 6 | **숨은 질문(금요일 오전)을 받은 뒤에는 설계·적재·예문을 바꾸지 않는다** | 그 전에 위 항목을 정해야 한다 |

---

## 8. 재현하는 법

```bash
git checkout taegyu && git pull
python -m pip install pandas neo4j rdflib owlrl         # 노트북까지 쓰려면 requirements 전체
python heritage_preprocess.py _data/heritage_raw.json out      # CSV 13종 + 점검
python heritage_schema_check.py                                # 온톨로지 점검
python heritage_load.py out                                    # Neo4j 적재 (.env에 NEO4J_PASSWORD, NEO4J_URI)
python heritage_baseline.py out _data/heritage_raw.json        # 기준값
python heritage_verify.py out                                  # 기준값과 자동 대조
```

`_data/`와 `out/`, `.env`는 저장소에 없습니다. 각자 로컬에 두세요. Neo4j는 이 프로젝트 전용 컨테이너를 따로 만들어 쓰는 것을 권합니다(다른 프로젝트와 섞이지 않도록 `MP` 라벨을 붙였고, `python heritage_load.py out --reset`은 `MP` 노드만 지웁니다).

## 변경 이력 — 관계 전면 개편 (12/16)

팀 관계표(이미지 2장)를 반영했다. `MENTIONS_HERITAGE`는 뺐고, 앞 개정에서 더했던 `EVENT_PERSON`·`role_type`·`in_reign`은 새 관계로 대체돼 제거했다.

| 관계 | 건수 | 비고 |
|---|---|---|
| `COMMEMORATES` | 17 | 표의 보강 대상(용산서원→최진립, 단계서당→권복흥) 포함 |
| `MENTIONS_PERSON {role, role_est}` | 306 | `role`은 근거 확정 3건(김호 고택·최진립 유품·최계종 별장) |
| `TOMB_OF` | 30 | 표는 선덕여왕릉 예시, 우리는 왕릉 전체 |
| `FOUNDED_BY` / `COMPLETED_BY` | 4 / 3 | 표는 2건(감은사지→문무왕·신문왕), 성덕대왕신종→혜공왕이 규칙으로 추가됨 |
| `REIGN_CONTEXT` | 16 | Heritage 13 + Site 3(기림사·분황사·흥륜사). kind: 창건 12·건립 2·사건 2 |
| `POSTHUMOUS_CONTEXT` | 2 | 이름은 제안 |
| `PARTICIPATED_IN` | 14 | 의병 임진·정유 10건 |
| `RELATED_EVENT` | 16 | 사건 5개(비담의 난·백제군 침입 추가) |

Q01은 인물 7명·유산 10건(신도비·정려비 포함)으로 바뀌었고, Q04의 석탑→유물은 '같은 Site의 유물'로 이어진다. 새 Cypher는 Neo4j에서 아직 실행해 보지 않았다.

## 변경 이력 — Site 기준 확대 (12/17)

Site를 30개에서 43개로 늘렸다. 추가한 13곳: 경주향교, 옥산서원, 독락당, 숭덕전, 석굴암, 백운암, 장항리 사지, 천군동 사지, 무열왕릉, 원성왕릉, 성덕왕릉, 동궁과 월지, 양동마을. `heritage_site`는 85줄에서 130줄(`PART_OF_SITE`).

- **Site 기준:** 대표 유산(이름이 곧 그 장소)과 딸린 유산이 함께 있거나, 설명문이 유물의 출토지로 부르는 곳. 남산·낭산·대릉원 같은 넓은 지역, 지명(○○동), 문중은 Site로 만들지 않는다(질문은 이름·본문 글자 검색으로 푼다).
- **대표/일부 구분(`site_role`):** 유산 이름에서 앞의 '경주'와 공백을 지운 값이 Site 이름(또는 Site 이름+'지', '○○ 지구'에서 '지구'를 뗀 이름)과 같으면 '대표', 아니면 '일부'. 종목(사적 등)은 보지 않는다(경주향교는 시도유형문화유산, 독락당은 보물, 양동마을은 국가민속문화유산). 대표 21곳(사찰·절터 9, 미추왕릉, 새 Site 11).
- **미추왕릉 예외:** `경주 미추왕릉`(3283)은 `미추왕릉 지구`의 대표로 잇는다(규칙: `이름(지구)`).
- **CSV의 `site_role`은 적재하지 않는다.** 현재 그래프의 관계는 `PART_OF_SITE` 하나다. TTL 팀안(Team_GraphRAG)의 `REPRESENTS_SITE`/`PART_OF_SITE` 구분을 구현할 때 이 칸을 쓴다.
- 기준값 Q01~Q05는 그대로다(기존 연결 85줄 유지, 추가 45줄).

