# 경주 문화유산 스키마 초안 v1 — 역량 질문 5개 기준

`11_재해온톨로지_스키마설계.ipynb`의 순서(질문 → 클래스냐 값이냐 → 도메인·레인지 → coverage → Neo4j 매핑)를 따라 만든 초안입니다.
함께 만든 파일은 다음과 같습니다.

| 파일 | 내용 |
|---|---|
| `heritage_ontology.ttl` | 클래스 8개, 관계 10개, 값 24개를 적은 온톨로지(Chunk·Activity 제외) |
| `heritage_schema.cypher` | 고유 제약, 인덱스, CSV → 관계 대응표, CQ 5개의 Cypher 질의 |
| `heritage_schema_check.py` | `kg_helpers.py`로 coverage, 매핑, CSV 칸 이름 일치를 점검 |
| `11_경주문화유산_스키마설계.ipynb` | 강의 노트북 11 방식의 설계 노트북(실행 결과 포함). 시대 롤백용 셀 3개가 `⚠️ 롤백 대상`으로 따로 있음 |
| `kg_helpers.py` | 올려 주신 강의 도우미(수정 없이 복사) |
| `heritage_preprocess.py` | 이 스키마의 칸 이름과 맞춘 전처리 (`gcode_name`을 `heritages.csv`에서 뺐고, `person_event`·`chunks` 표는 만들지 않으며 `heritage_event` 표를 만듭니다) |

**확인한 것** (`heritage_schema_check.py`, 강의 도우미 `kg_helpers.py` 사용)
- `coverage`: CQ 5개 모두 필요한 이름이 설계에 있습니다(✅).
- `schema_from_ontology`: 매핑 안 된 것이 없고, 제약 9개를 만들 수 있습니다.
- CSV 칸 이름 ↔ 온톨로지 값 이름: 8개 클래스 모두 일치합니다.

**아직 하지 않은 것**
- Neo4j에 적재하지 않았습니다. 클래스 8개로 바꾼 뒤 전처리(`_data`가 이 환경에 없어)를 다시 돌려 보지 못했으므로, 아래 기준값(특히 CQ1의 8건)은 로컬에서 재확인이 필요합니다. 기준값은 전처리 CSV를 pandas로 세어 얻은 값입니다.
- `cq_lint`는 아직 돌리지 않았습니다(6장 확인 6).
- "안 쓰인 이름"은 0개입니다. 전처리를 먼저 만들면서 딸려 온 6개(`kind_code`, `bcode_name`, `is_masked`, `person_type`, `MENTIONS_EVENT`, `REPRESENTED_BY`)는 뺐습니다.

---

## 1. 질문 5개와 필요한 것 (5-1, 5-2)

| CQ | 질문 | 필요한 것 |
|---|---|---|
| 1 | 임진왜란·정유재란 때 경주에서 의병으로 활동한 인물을 조명하는 특별전을 연다. 관련 유산은? | 유산, 사건, 인물, 인물의 활동 역할(의병) |
| 2 | 천마총·금관총에서 출토된 유물 중 국립경주박물관이 관리하는 유산을 출토지별·유형별로 분류해 줘. | 유산, 출토지, 유형, 관리기관 |
| 3 | 통일신라 시대 모든 문화유산을 종목별로 분류했을 때 종목별 문화유산 개수는 각각 몇 개인가? | 유산, 시대(묶음), 종목 |
| 4 | 문무왕 FOUNDED_BY ∩ 신문왕 COMPLETED_BY → Site → 석탑(이름에 '석탑') · 같은 Site의 유물 → MANAGED_BY | 감은사 → 석탑(343, 경주시) → 사리장엄구(473, 국립경주박물관) |
| 5 | 선덕여왕 특별전: 재위기의 사건·업적과 관련된 유산을 선정하고 각 유산이 선덕여왕과 어떻게 연결되는지 설명하는 계획 | 인물, 유산, 연결 방식(역할), 근거 문장 |

`cq_lint` 기준으로 보면 CQ1·CQ5는 "답이 이름·숫자로 나오는 말(몇·가장·어느·어떤)"이 없어 걸릴 가능성이 큽니다. 노트북처럼 "관련 유산은 모두 몇 건이고 무엇인가?" 식으로 답의 모양을 드러내게 다듬으면 좋습니다(→ 6장 확인 6).

## 2. 클래스냐 값이냐 (5-4)

열마다 종류 수를 세어 정했습니다.

| 원본 열 | 종류 수 | 판단 | 이유 |
|---|---|---|---|
| 종목 `ccmaName` | 12 | 노드 `Designation` | CQ3의 답("종목별")이 이름이고 여러 유산이 공유합니다 |
| 유형 `gcode>bcode>scode` | 82 | 노드 `HeritageType` | CQ2 "유형별" 분류의 축. 분류 4단 이름이 없으면 2단 이름을 쓰고, 1단+이름이 같으면 한 노드로 합칩니다 |
| 관리기관 `ccbaAdmin` | 64 | 노드 `Organization` | CQ2·CQ4에서 필터이자 답입니다 |
| 시대 `ccceName` | 116 | **노드 `Era` 6개(삼국·신라·통일신라·고려·조선·근대) + 값 `era_raw`(원문) + 값 `era_basis`(근거)** | 원문 116종은 98종이 유산 1건뿐이라 노드로 쓸모가 없습니다. 원문 조건 질문은 `era_raw`로, 시대 이동은 `Era`로 풉니다 |
| 출토지·사찰 | 29 | 노드 `Site` | CQ2 출토지별, CQ4 사찰의 축 |
| 인물 | 72 | 노드 `Person` | CQ1·4·5의 중심 |
| 사건 | 3 | 노드 `Event` | CQ1에서 유산과 `RELATED_EVENT`로 이어집니다 |
| 설명문 조각 | 527 | 그래프 밖 | 팀 회의 결정으로 노드로 두지 않습니다. 청크·임베딩 파일은 그대로 두고 그래프 밖에서 검색해 `heritage_id`로만 잇습니다 |
| 유산–사건 연결 | — | 관계 `RELATED_EVENT {role_est, evidence}` | 팀 회의 결정으로 Activity 노드를 두지 않고, 같은 문장에 인물·사건이 함께 나온 유산을 사건과 직접 잇습니다 |
| 명칭·설명문·번호 | — | 값 | 개체로 공유되지 않습니다 |

## 3. 클래스와 관계 (5-3, 5-5)

```text
(Heritage)-[:HAS_DESIGNATION]->(Designation)
(Heritage)-[:OF_TYPE]->(HeritageType)
(Heritage)-[:MANAGED_BY]->(Organization)
(Heritage)-[:OWNED_BY]->(Organization)               // 소유자. 관리기관과 같은 이름이면 같은 노드
(Heritage)-[:FROM_ERA]->(Era)                         // 시대를 못 정한 유산은 관계 없음(114건)
(Heritage)-[:PART_OF_SITE {rule}]->(Site)              // 출토지·사찰·지구 (85건, 한 유산이 둘에 속할 수 있음)
(Heritage)-[:MENTIONS_PERSON {role, role_est, evidence}]->(Person)   // role: 근거로 확정(고택·유품·별장 3건), role_est: 규칙 추정
(Heritage)-[:COMMEMORATES {evidence}]->(Person)        // 제향·추모·사당 등으로 기리는 대상(17건)
(Heritage)-[:TOMB_OF]->(Person)                        // 능·묘의 주인(30건)
(Heritage)-[:FOUNDED_BY {evidence}]->(Person)          // 건립·창건 주체(4건)
(Heritage)-[:COMPLETED_BY {evidence}]->(Person)        // 완성 주체(3건)
(Heritage|Site)-[:REIGN_CONTEXT {kind, year, evidence}]->(Person)   // 재위기에 일어난 일. kind: 건립·창건·사건 (Heritage 13 + Site 3)
(Heritage)-[:POSTHUMOUS_CONTEXT {kind, evidence}]->(Person)         // 사후 유언 관련(2건). 이름은 제안
(Person)-[:PARTICIPATED_IN {role, area, evidence, source_id}]->(Event)   // 사건 참여(14건). area는 설명용 속성
(Heritage)-[:RELATED_EVENT {evidence}]->(Event)        // 설명문에 사건이 나오는 유산(16건)
// 설명문 조각(Chunk)은 그래프에 없음: 그래프 밖(heritage_emb.npy)에서 k=4 검색 → 청크의 heritage_id로 Heritage 조회
```

구조도 — 대부분 `Heritage`에서 시작하고, `REIGN_CONTEXT`는 `Site`에서도, `PARTICIPATED_IN`은 `Person`에서 시작한다.
`MANAGED_BY`와 `OWNED_BY`는 같은 `Organization` 노드로 들어가는 두 갈래다. (적재된 그래프에서는 모든 노드에 `MP` 라벨이 함께 붙고, 유산 키는 `id`로 들어간다.)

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

| 클래스 | 키 | 값 |
|---|---|---|
| Heritage | `heritage_id`(원본 `id`) | `no`, `name`, `overview`, `era_raw`, `era_basis`, `latitude`, `longitude`, `bcode_name`, `mcode_name` |
| Designation | `kind_name` | — |
| HeritageType | `type_id` | `type_name`, `gcode_name` |
| Organization | `org_id` | `org_name` |
| Era | `era_id` | `era_name` |
| Site | `site_id` | `site_name` |
| Person | `person_id` | `person_name` |
| Event | `event_id` | `event_name` |

**공통 질문을 위해 더한 것**: 소유자(`OWNED_BY`, 관리기관과 같은 `Organization` 노드로 합침 — C02 "불국사가 소유하거나 관리하는 국보"), 좌표(`Heritage.latitude`·`longitude` — C03 "직선거리 500m"), 분류 2·3단 원본(`Heritage.bcode_name`·`mcode_name` — C01 "불교 관련 유산": 원본 분류 `종교신앙>불교`, `불교조각`, `불교회화`, `불교공예`). 유형 노드(`HeritageType`)는 4단 이름 중심이라 2·3단이 사라져서 유산 프로퍼티로 따로 둔다.

**빼는 것**: 한자 명칭, 시도·시군구, 소재지, 수량, 지정일, 이미지, 분류 3단. 5개 질문 어디에도 쓰이지 않습니다. 팀이 앞서 정한 노드 중 Material, Place, ObjectType의 세부 등도 이번 질문에는 쓰이지 않아 넣지 않았습니다.

## 4. CQ가 데이터로 답이 나오는지 (전처리 CSV로 세어 본 기준값)

우리 역량 질문은 Q01~Q05로 새로 정리했다(문장은 README 3장). 아래는 질문별 정답 경로와 기준값이다.

| Q | 경로 | 기준값 |
|---|---|---|
| 1 | Person -PARTICIPATED_IN{role:의병}→ Event(임진·정유) ; Heritage -COMMEMORATES / MENTIONS_PERSON{role}→ Person ; Heritage → Designation | 의병 인물 9명, 연결 유산 10건(인물 7명): 김호(4836) · 최계종(7738) · 최진립(7755·10727·20581·20582) · 최봉천(13819) · 이방린(7743) · 권복흥(13939) · 김석견(14045). 권응수·박의장은 연결 유산 없음 |
| 2 | Site(천마총·금관총·미추왕릉 지구) ← PART_OF_SITE ← Heritage(gcode_name=유물) → 종목, 관리기관 | 천마총 10 · 금관총 2 · 미추왕릉 지구 8(황남대총 6·토우장식 장경호·계림로 보검). 모두 국립경주박물관 |
| 3 | Era(통일신라시대) ← FROM_ERA ← Heritage(gcode_name=유물) → MANAGED_BY, HAS_DESIGNATION | 합계 25건: 경주시 15 · 국립경주박물관 7 · 불국사 2 · 불국사박물관 1. 경주시가 아닌 기관 관리 유물 10건의 명칭. 연대 추정 1건(안압지 출토 금동판 불상 일괄)을 롤백하면 24건 |
| 4 | 문무왕 FOUNDED_BY ∩ 신문왕 COMPLETED_BY → Site → 석탑(이름에 '석탑') · 같은 Site의 유물 → MANAGED_BY | 감은사 → 석탑(343, 경주시) → 사리장엄구(473, 국립경주박물관) |
| 5 | (Heritage 또는 Site) -REIGN_CONTEXT{kind∈건립·창건}→ Person(선덕여왕) | Heritage 11건: 330·331·2365·2420·3230·3233·13713·13776·18175·20516·22284 + Site 기림사·분황사·흥륜사. 사건 kind 2건(부산성·명활성)은 RELATED_EVENT로도 연결 |

공통 질문 C01~C05의 기준값은 `heritage_baseline.py`가 계산한다(변경 없음).

## 5. 설계 근거로 남긴 발견

- **인물과 사건을 직접 이으면 결과가 틀어집니다.** CQ1을 `Person → Event`만으로 풀면 12건이 나옵니다(8건 정답에 11685, 20581, 20582, 22284가 더해짐). 최진립·김호가 다른 유산 본문에 스치듯 나오기 때문입니다. 그래서 유산에서 사건으로 가는 `RELATED_EVENT`(같은 문장에 인물·사건이 함께 나온 유산만)를 두고, 인물 정보는 `MENTIONS_PERSON`에서 가져옵니다.
- **원본에는 "인물이 사건에 참여했다"는 칸이 없습니다.** 앞서 짚은 관계 부족을 `RELATED_EVENT`가 메웁니다. 단, 같은 문장에 인물과 사건이 함께 나오는지를 보는 추정 규칙입니다.

## 6. 확인하고 수정할 것

아래는 중요한 순서입니다. 1~4번은 스키마 모양이 달라지는 결정이고, 5번 이하는 내용 확인입니다.

| # | 확인할 것 | 초안의 선택 | 바꾸면 |
|---|---|---|---|
| 1 | **Activity를 둘지(결정됨).** 팀 회의에서 **제외**, 대신 `RELATED_EVENT {role_est, evidence}` 관계로 대체 | `Heritage→Event` 관계. 같은 유산·사건에 인물이 여럿이면 우선순위 높은 역할 한 줄만 남김 | 인물별 역할이 필요하면 `MENTIONS_PERSON`의 역할을 함께 조회. 인물→사건 직접 연결은 CQ1이 12건이 되어 쓰지 않음 |
| 2 | **종목·유형·시대를 노드로 둘지 값으로 둘지** | 모두 노드 | 값으로 바꾸면 `Heritage.kind_name`처럼 되어 노드가 줄지만 "종목 노드를 거치는 질의"가 사라짐 |
| 3 | **시대 묶음(결정됨).** Era 6개 노드, 원문은 `era_raw`, 근거는 `era_basis` | 원문에 시대 이름이 있는 229건은 `원문`으로, 연대·세기만 있어 사람이 정한 15건(12 + 근대 3)은 `연대 추정`으로 묶음. 24건은 4개 밖이라 고려·근대 노드를 더함 | 15건은 `ERA_INFERRED`를 비우거나 `--no-infer-era`로 롤백(노트북의 ⚠️ 셀 3개). 시대 관계 없는 유산은 114건(빈 값 111 + 신생대·미상 3) |
| 4 | **Chunk(결정됨).** 팀 회의에서 스키마에서 **제외**. 그래프 밖에서 벡터 검색(k=4)하고 `heritage_id`로만 그래프에 연결 | 청크·임베딩 파일은 그대로 사용. 벡터 인덱스·`chunks.csv`·Chunk 노드 없음 | 노드로 되돌리면 `Chunk` 클래스·`CHUNK_OF`·벡터 인덱스 복원 필요 |
| 5 | **인물 사전(`PERSONS`, 72명)에 빠진 인물** | 신라 왕 + CQ에 나온 인물 + 의병 인물만 | 사전에 없는 인물은 노드가 되지 않음. 이희룡의 아들 이문진 등 필요한 인물을 추가 |
| 6 | **CQ 문장** | 위 1장 그대로 | `cq_lint`를 통과하게 CQ1·CQ5의 답의 모양(건수, 목록)을 드러내게 다듬기 |
| 7 | **역할 규칙의 정확도(`role_est`)** | 낱말 규칙. 예: 문무왕 "건립·창건" 후보가 11건이고 감은사 2건만 정답 | 질의에서 두 사람의 역할을 교집합으로 걸러 쓰지만, 역할이 틀린 항목은 `evidence`를 보고 수정 |
| 8 | **의병 역할의 오류** | 같은 문장에 "의병"이 있으면 사전 속 의병·무신 모두에게 '의병'을 붙임 | 박의장(경주판관)이 '의병'으로 붙음. 사람 단위 구분이 필요하면 인물별 정답을 수동으로 지정 |
| 9 | **CQ5의 진덕여왕릉(3242)과 보리사마애석불(7668)** | 둘 다 역할 "언급"이라 역할로는 구분이 안 됨 | 진덕여왕릉만 빼려면 수동 제외 목록이 필요(앞 문서에서도 판단 사항이었음) |
| 10 | **Site 추출 규칙(…총·…사지·…사로 끝나는 이름)** | 29곳을 만들고 본문 규칙('○○총에서 출토')은 한 번도 쓰이지 않음 | `sites.csv`를 보고 빠진 유적(이름에 없는 출토지)·잘못 묶인 것을 확인 |
| 11 | **CQ4가 이름 문자열에 기대는 부분** | 석탑을 `name CONTAINS '석탑'`으로 찾고, 유물은 같은 Site의 `gcode_name='유물'`로 찾음(`MENTIONS_HERITAGE` 제거) | 다른 사찰에는 일반화가 약함 |
| 12 | **관계 이름과 라벨 영문 표기** | `FROM_ERA`, `MANAGED_BY` 등은 팀이 앞서 정한 이름을 따름. 나머지는 새로 지음 | 팀 설계와 이름을 맞출 것(예: `FOUNDED_BY`를 `MENTIONS_PERSON {role_est}`로 대체한 점) |
| 13 | **키를 `heritage_id`(원본 `id`)로 한 것** | 청크·임베딩의 `heritage_id`와 같은 값 | `no`는 값으로만 남음. 문서에서 `no`로 인용하고 있어 둘을 함께 둠 |

| 14 | **인물 관계를 목적별로 분리(팀 관계표 반영).** `FOUNDED_BY`·`COMPLETED_BY`·`TOMB_OF`·`COMMEMORATES`·`REIGN_CONTEXT`·`POSTHUMOUS_CONTEXT`·`PARTICIPATED_IN` | `role_type`·`in_reign`·`EVENT_PERSON`·`MENTIONS_HERITAGE`는 제거 | 이름·속성은 팀과 확정 |
| 15 | **재위기 `REIGN_CONTEXT {kind, year}`** | 선덕여왕(632~647)만 판정. 시기 정보가 없으면 만들지 않음(‘재위기 아님’ 사례는 이 데이터에 0건) | 다른 왕도 판정하려면 `REIGNS`에 추가 |
| 16 | **Q05의 기림사 계열 5건·분황사 당간지주** | 사찰의 창건 기록(선덕여왕 12년·3년)이라 재위기로 잡힘. 유산 자체는 조선·통일신라시대 | 유산 자체의 시대로 다시 거르려면 질의에 `Era` 조건을 더하고 기준값을 6건으로 줄임 | 이제 Site 수준 `REIGN_CONTEXT`(기림사·분황사·흥륜사)로도 표현됨.
| 17 | **Q01의 인물 단위 관계 `PARTICIPATED_IN`** | `Person → Event {role, area, evidence, source_id}`, `area`는 설명용 속성(필터 아님) | 인물→유산은 `COMMEMORATES`·`MENTIONS_PERSON{role}`로 잇는다 |
| 18 | **'미추왕릉 지구' Site** | 설명문 "○○왕릉 지구" 규칙 + 황남대총 유물은 상위 유적으로 지구에 포함 | 황남대총 6건 중 5건이 설명문에 지구를 적고 1건(2308)은 상위 유적 규칙으로 들어감 |

### 결정된 것

| 항목 | 결정 |
|---|---|
| 1. Activity | **제외**, `RELATED_EVENT` 관계로 대체(팀 회의) |
| 2. 종목·유형 | **노드**로 둠(`Designation` 12종, `HeritageType` 82종) |
| 3. 시대 | Era 6개 노드 + `era_raw` 값 + `era_basis` 값(`원문`/`연대 추정`). 연대 추정 15건은 롤백 가능 |
| 4. Chunk | **스키마에서 제외**(팀 회의). 그래프 밖 검색 + `heritage_id` 연결 |
| 5. 안 쓰인 이름 6개 | **모두 뺌**(`kind_code`, `bcode_name`, `is_masked`, `person_type`, `MENTIONS_EVENT`, `REPRESENTED_BY`) |
| CQ3 | "통일신라 시대 모든 문화유산을 종목별로 분류했을 때 종목별 문화유산 개수는 각각 몇 개인가?"로 바꿈. Era 노드로 풀며 정답은 보물 43·사적 34·국보 18·시도유형문화유산 5·문화유산자료 2(합계 102) |

**CQ3의 답은 롤백에 따라 달라집니다.** 질문이 시대 노드 기준이라 연대 추정 3건(안압지 출토 금동판 불상, 용강동 고분, 춘양교지와 월정교지)이 답에 들어 있습니다. 롤백하면 합계가 102건에서 99건으로 줄고 보물 42·사적 32가 됩니다. 시대 칸이 비어 있는 111건은 통일신라 유산이 있더라도 세지 못합니다. `era_raw`로 거는 원문 조건 질의는 `heritage_schema.cypher`의 CQ3-c에 남겼습니다.

**연대 추정 15건 중 애매한 것**: 경주 황성동 고분(7세기 중반)은 통일(676) 이전이라 신라시대로 넣었지만 경계라 애매합니다. "고려시대 ∼ 조선후기"처럼 두 시대에 걸친 원문은 조선시대로 들어가고(원문 기준이라 `원문`으로 표시), "삼국(신라)시대"는 삼국시대로 들어갑니다.

## 7. 다음 단계

1. 6장 5번 이하(내용 확인)를 팀에서 확인해 수정합니다. 구조 결정(1~4번)은 끝났습니다.
2. 고친 뒤 `python heritage_schema_check.py`로 coverage·매핑·CSV 일치를 다시 확인합니다.
3. Neo4j에 적재한 뒤 `heritage_schema.cypher`의 CQ 질의 결과를 4장의 기준값과 맞춰 봅니다.
