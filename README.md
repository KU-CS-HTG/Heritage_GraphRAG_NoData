# Heritage_GraphRAG — 경주 문화유산 GraphRAG (KU-CS-HTG)

경주시 국가유산 358건으로 **지식그래프(Neo4j) + GraphRAG**를 만드는 미니프로젝트 저장소입니다.
우리 조의 관점은 **국립경주박물관 큐레이터**가 특별전을 기획할 때 던질 법한 질문에 답하는 그래프입니다.

> 이 README는 (1) 지금까지 구현한 것, (2) 팀원이 확인·결정해야 할 것, (3) 앞으로 할 일을 정리합니다.
> 데이터는 수업 안에서만 쓰므로 외부에 올리지 않습니다. `.env`(API 키)는 절대 커밋하지 않습니다(`.gitignore`에 등록됨).

---

## 1. 한눈에 보기

```
CQ(역량 질문) 정의  →  전처리(CSV)  →  온톨로지(스키마)  →  Neo4j 적재  →  GraphRAG  →  질문 실행
   ✅ 완료              ✅ 완료          ✅ 초안 완료         ⬜ 예정        ⬜ 예정        ⬜ 예정
```

| 단계 | 상태 | 산출물 |
|---|---|---|
| 역량 질문(CQ) 설계 | ✅ | 이 README 3장 (제안서 원문은 git 이력에 보관) |
| 전처리 (JSON → 노드/관계 CSV) | ✅ | `heritage_preprocess.py` → `out/*.csv` |
| 스키마 설계 (온톨로지·Cypher·검증) | ✅ 초안, 팀 검토 필요 | `heritage_ontology.ttl`, `heritage_schema.cypher`, `heritage_schema_check.py`, `11_경주문화유산_스키마설계.ipynb`, `docs/heritage_schema_draft.md` |
| Neo4j 적재 + CQ 쿼리 검증 | ⬜ | (수업 스타터 노트북 2·3절) |
| 설명문 벡터 검색(그래프 밖)·GraphRAG | ⬜ | (수업 스타터 노트북 4·5절) |
| 질문 실행·결과 저장·정리 | ⬜ | (수업 스타터 노트북 6·7절) |

---

## 2. 저장소 구조

```
Heritage_GraphRAG/
├── _data/                          # 수업 제공 데이터 — ⚠️ 저장소에 없음(.gitignore). 각자 로컬에 직접 둔다
├── heritage_preprocess.py          # 전처리: raw JSON → CSV 13종
├── heritage_ontology.ttl           # 온톨로지 (클래스 8 · 객체속성 10 · 데이터속성 24)
├── heritage_schema.cypher          # 제약·인덱스·CSV→관계 매핑·CQ1~5 Cypher
├── heritage_schema_check.py        # 온톨로지 검증 (coverage·매핑·CSV 열 일치)
├── heritage_load.py                # 전처리 CSV → Neo4j 적재 (MP 라벨, 유산 키 id, 적재 후 수 대조)
├── heritage_graphrag_config.py     # 5단계: Text2Cypher 보충 설명·예문 3개·그래프 확장 질의 (노트북에서 import)
├── heritage_verify.py              # 질문별 Cypher를 Neo4j에서 실행해 기준값과 대조 (C01~C05·CQ1~5)
├── heritage_baseline.py            # 공통 질문 C01~C05 기준값 계산 (out/*.csv 기준)
├── kg_helpers.py                   # 수업 제공 헬퍼 (수정 없이 사용)
├── 11_경주문화유산_스키마설계.ipynb    # 스키마 설계 과정 노트북 (실행 결과 포함)
├── docs/
│   ├── heritage_schema_draft.md    # 스키마 설계 근거·결정·확인 목록 ★
│   └── implementation_plan.md      # 공통 질문 5개 기준 구현 계획(단계별)
└── out/                            # 전처리 결과 CSV — ⚠️ 저장소에 없음(.gitignore). 스크립트로 직접 생성
```


> **이 저장소에는 데이터(`_data/`)와 전처리 결과(`out/`)가 없습니다.** 프로젝트 방침상 올리지 않습니다. 아래 5장대로 로컬에서 만드세요.

---

## 3. 우리 조의 역량 질문(CQ) 5개

공통 질문 5개(수업 제공 `common_questions.json`)와 별개로, 큐레이터 관점의 조별 질문입니다.
전처리 결과로 계산한 **기준값(baseline)** 을 함께 적었습니다. Neo4j 적재 후 이 값과 일치해야 합니다.

| # | 유형 | 질문 | 기준값 (전처리 검증, `heritage_baseline.py`) |
|---|---|---|---|
| Q01 | 다중 홉 | 임진왜란·정유재란 때 의병으로 활동한 인물을 조명하는 특별전을 연다. 인물마다 관련된 유산은 무엇이며, 그 종목은 각각 무엇인가? | 의병 인물 **9명**(권응수·박의장은 연결 유산 없음), 연결 유산 **10건**·인물 7명: 김호(4836 월암종택) · 최계종(7738 육의당) · 최진립(7755 유품, 10727 용산서원, 20581 신도비, 20582 정려비) · 최봉천(13819) · 이방린(7743) · 권복흥(13939) · 김석견(14045) |
| Q02 | 다중 홉 | 신라 고분 출토 유물 특별전을 연다. 천마총·금관총·미추왕릉 지구에서 출토된 유물을 출토지별로 묶어 종목과 관리기관을 알려줘. | 천마총 **10**(국보 4·보물 6) · 금관총 **2**(국보 2) · 미추왕릉 지구 **8**(국보 2·보물 6, 황남대총 6 + 토우장식 장경호 + 계림로 보검), 모두 국립경주박물관 관리 |
| Q03 | 집계 | 통일신라 특별전의 출품 협의 대상을 정리하려 한다. 시대가 통일신라인 유물(유형 분류 '유물')을 관리기관별로 묶어 종목별 건수와 합계를 알려 주고, 경주시가 아닌 기관이 관리하는 유물은 명칭도 알려줘. | 합계 **25건**: 경주시 15(보물 14·국보 1) · 국립경주박물관 7(보물 5·국보 2) · 불국사 2(국보 2) · 불국사박물관 1(국보 1). 경주시가 아닌 기관 관리 유물 **10건**의 명칭 (연대 추정 1건 롤백 시 24건) |
| Q04 | 다중 홉 | 문무왕이 건립을 시작하고 신문왕이 완성한 사찰을 주제로 호국 사찰 특별전을 연다. 그 사찰은 무엇이고, 사찰 석탑에서 발견된 유물은 무엇이며, 석탑과 유물은 각각 어느 기관이 관리하는가? | 감은사 → 석탑(343, 관리 **경주시**) → 같은 Site 유물 사리장엄구(473, 관리 **국립경주박물관**) |
| Q05 | 국소 사실 | 신라 최초의 여왕 선덕여왕을 주제로 특별전을 연다. 선덕여왕 재위기 때 건립, 창건, 완성된 문화유산들에는 무엇이 있는지 알려줘. | **11건**: 분황사 모전석탑(330)·첨성대(331)·기림사 대적광전(2365)·기림사 소조비로자나삼불좌상(2420)·황룡사지(3230)·흥륜사지(3233)·기림사진남루(13713)·경주기림사소장유물(13776)·분황사지(18175)·분황사 당간지주(20516)·기림사 응진전(22284) |

> 이 질문들은 이전 5개를 다듬은 것입니다(이전 질문과 기준값은 git 이력에 있습니다). 역량 질문 이름은 노트북·코드에서 `Q01`~`Q05`(검증 스크립트 안에서는 `CQ1`~`CQ5`)입니다.

질문 유형은 모두 **다중 홉(글)** 계열이며, 정답 집합과 합격 기준(예: 의병 8개 중 6개 이상)은
과거 커밋의 `CQ_md/*_proposal.md` 에 있었습니다(현재는 삭제됨, `git log -- CQ_md` 로 복원 가능).

---

## 4. 구현한 것

### 4-1. 전처리 — `heritage_preprocess.py`

`heritage_raw.json` → 그래프 적재용 CSV 13종을 만듭니다. **규칙 기반**이며 LLM을 쓰지 않습니다(재현 가능).

```bash
python heritage_preprocess.py _data/heritage_raw.json out          # 기본 (시대 연대 추정 포함)
python heritage_preprocess.py _data/heritage_raw.json out --no-infer-era   # 연대 추정 롤백
```

| CSV | 내용 | 행 수 |
|---|---|---|
| `heritages` | 유산 (id·번호·이름·종목·유형·관리기관·시대·개요) | 358 |
| `kinds` | 종목 | 12 |
| `types` | 유형 (대분류+유형명 기준) | 82 |
| `organizations` | 소유·관리기관 | 64 |
| `eras` | 시대 | 6 |
| `sites` | 사찰·고분·지구·서원·향교·암자·왕릉·마을 등 장소(이름 패턴 + 사전 `SITE_EXTRA`) | 43 |
| `persons` / `events` | 인물 / 사건 (사전 기반) | 72 / 5 |
| `heritage_site` | 유산 ↔ 장소(이름·사전·본문 출토·본문 지구·상위 유적). `site_role`=대표(유산 이름이 곧 그 장소 21건)/일부 | 130 |
| `heritage_owner` | 유산 ↔ 소유자(관리기관과 같은 Organization 노드) | 확인 필요(전처리 재실행 후 기록) |
| `heritage_person` | 유산 ↔ 인물 언급 (`role`=근거로 확정 3건, `role_est`=규칙 추정 세부 역할, `evidence`) | 306 |
| `heritage_commemorates` | 유산 → 인물, 제향·추모·사당 등으로 기리는 대상 | 17 |
| `heritage_tomb_of` | 능·묘 → 주인 인물 | 30 |
| `heritage_founded_by` / `heritage_completed_by` | 건립·창건 주체 / 완성 주체 | 4 / 3 |
| `reign_context` | 재위기에 일어난 일 (Heritage 13 + Site 3행, `kind`·`year`·`evidence`) | 16 |
| `heritage_posthumous` | 사후 유언 관련 (관계 이름은 제안) | 2 |
| `person_event` | 인물 → 사건 참여 (`role`·`area`·`evidence`·`source_id`) | 14 |
| `heritage_event` | 유산 ↔ 사건 (설명문에 사건이 나온 것, `evidence`만) | 16 |

실행 마지막에 CQ1~5 기준값을 출력해 검증합니다.

**설명문에서 추정한 값은 열 이름에 `_est`를 붙입니다**(예: `role_est`). 원문 값과 구분하기 위함입니다.

### 4-2. 스키마(온톨로지) 설계

수업 노트북(05 → 07)의 순서를 따랐습니다: **CQ → 클래스냐 값이냐 → domain/range → coverage → Neo4j 매핑**.

**클래스 8개** (Chunk·Activity는 팀 회의에서 제외)

| 클래스 | 설명 | Neo4j 라벨 |
|---|---|---|
| Heritage | 문화유산 (358) | `Heritage` |
| Designation | 종목 (국보·보물·사적 …) | `Designation` |
| HeritageType | 유형 | `HeritageType` |
| Organization | 소유·관리기관 | `Organization` |
| Era | 시대 6종 | `Era` |
| Site | 사찰·고분 등 장소 | `Site` |
| Person | 인물 | `Person` |
| Event | 사건 (임진왜란·정유재란 등) | `Event` |

**관계 15개** (`REIGN_CONTEXT`는 Heritage·Site 양쪽에서 출발): `HAS_DESIGNATION`, `OF_TYPE`, `MANAGED_BY`, `OWNED_BY`, `FROM_ERA`, `PART_OF_SITE`, `MENTIONS_PERSON`,
`COMMEMORATES`, `TOMB_OF`, `FOUNDED_BY`, `COMPLETED_BY`, `REIGN_CONTEXT`, `POSTHUMOUS_CONTEXT`, `PARTICIPATED_IN`, `RELATED_EVENT`

#### 팀이 합의한 핵심 설계 결정

| 결정 | 내용 | 이유 |
|---|---|---|
| **Activity 제외 → `RELATED_EVENT` + `PARTICIPATED_IN`** | 유산→사건은 `RELATED_EVENT {evidence}`, 인물→사건은 `PARTICIPATED_IN {role, area, evidence, source_id}`로 나눔 | Q01 인물 단위 질의. `area`는 설명용 속성이며 필터로 쓰지 않음 |
| **인물 관계를 목적별로 분리** | 건립 `FOUNDED_BY`·완성 `COMPLETED_BY`·능묘 `TOMB_OF`·제향 `COMMEMORATES`·재위기 `REIGN_CONTEXT {kind, year}`·사후 `POSTHUMOUS_CONTEXT`. `MENTIONS_PERSON`은 언급 전반(`role`은 근거 확정 3건, `role_est`는 추정) | 팀 관계표 반영. 기존 `role_type`·`in_reign`·`EVENT_PERSON`·`MENTIONS_HERITAGE`는 제거 |
| **Site '지구'** | 설명문의 "미추왕릉 지구"를 Site로 추가하고, 황남대총 유물은 지구에도 속하게 함 | Q02 출토지 '미추왕릉 지구' |
| **종목·유형은 노드** | 값(속성)이 아니라 노드 | CQ3처럼 종목별 집계·탐색이 핵심 |
| **시대 6노드** | 삼국·신라·통일신라·고려·조선·근대 | 원문 시대 표기가 116종이라 그대로는 노드로 부적합 |
| **원문 보존** | `Heritage.era_raw`(원문), `Heritage.era_basis`(`원문` / `연대 추정`) | 정규화해도 원문으로 되돌리고 구분 가능 |
| **Chunk는 그래프 밖** | 설명문 조각·임베딩은 스키마에서 제외. 그래프 밖(`heritage_emb.npy` 내적, k=4)에서 검색하고 `heritage_id`로만 그래프와 연결 | 팀 회의 결정. 벡터 인덱스 없이 numpy로 검색 |
| **미사용 이름 제거** | `kindCode`·`bcodeName`·`isMasked`·`personType`·`mentionsEvent`·`representedBy` | CQ가 쓰지 않는 이름은 스키마에 두지 않음 |

#### ⚠️ 롤백 대상 — 시대 "연대 추정" 15건

원문 시대 칸이 비어 있거나 연대/세기만 적힌 유산 15건을 연대로 시대에 넣었습니다
(세기·연대만 12건 + 근대 연도만 3건). 모두 `era_basis = '연대 추정'` 이며, CQ3처럼
원문 기준 집계가 필요할 땐 이 값으로 구분합니다. 되돌리려면 `--no-infer-era` 로 전처리를 다시 돌리거나
`heritage_preprocess.py`의 `# ▼▼▼ 롤백 대상` 블록(`ERA_INFERRED`, `ERA_INFERRED_EXTRA`)을 비웁니다.
노트북 `11_…` 의 `⚠️ 롤백 대상 ①②③` 셀에 목록과 전·후 비교가 있습니다.

### 4-3. 검증

```bash
python heritage_schema_check.py
```

`kg_helpers`로 확인합니다: 모든 CQ가 온톨로지로 답 가능(coverage ✅) · 안 쓰이는 이름 0 ·
Neo4j로 매핑 안 된 항목 0 · CSV 열 ↔ 온톨로지 속성 일치(8개 클래스 모두 ✅).

---

## 5. 시작하기 (팀원용)

```bash
# 1) 클론 & 가상환경 (수업과 같은 환경)
git clone <새 저장소 URL>
cd <저장소 폴더>

# 0) 수업 제공 데이터를 받아 `_data/` 폴더에 둔다 (heritage_raw.json 등 — 저장소에 없음)
# Windows: .venv\Scripts\activate  /  macOS·Linux: source .venv/bin/activate

# 2) 전처리 → out/*.csv (out/ 이 없으면 새로 생성)
python heritage_preprocess.py _data/heritage_raw.json out

# 3) 스키마 검증
python heritage_schema_check.py
```

- 필요 패키지: `pandas`, `numpy`, `rdflib`, `owlrl` (수업 환경에 포함)
- `.env`(`OPENAI_API_KEY`, `NEO4J_PASSWORD`)는 개인 PC에만 두고 **절대 커밋하지 않습니다**
- 우리 조가 만드는 Neo4j 노드에는 **`MP` 라벨**을 추가로 붙입니다(수업 그래프와 같은 DB 공유). 마지막에 스타터 노트북 7절로 `MP` 노드만 삭제합니다

---

## 6. 앞으로 할 일

### 6-1. 팀 확인·결정이 필요한 것 (자세한 내용: `docs/heritage_schema_draft.md` 6장). 2026-12-16 관계 전면 개편: 위 관계 목록·CSV 표가 최신

- [ ] **Q05(선덕여왕 재위기) 기림사 계열 5건** — 기림사가 선덕여왕 12년(643)에 창건됐다는 문장 때문에 대적광전·응진전·진남루·소조비로자나삼불좌상·소장유물이 '재위기 건립·창건'으로 잡힘. 유산 자체는 조선시대(시대 칸 참고)라 포함할지 팀이 정해야 함. 분황사 당간지주(통일신라)도 같은 경우. 이 데이터의 선덕여왕 build 11건은 모두 재위기이고 '재위기 아님'은 0건(판정 규칙은 `in_reign()` 단위 시험으로 확인)
- [ ] **Q01 인물 사전의 박의장** — 경주판관인데 같은 문장에 '의병'이 있어 삼괴정(7743)의 의병 인물로 들어감
- [ ] **인물 사전 누락 점검** — 사전(72명)에 없는 인물이 설명문에 있는지
- [ ] **역할 규칙 정확도** — 건립·창건/완성/능묘/유언/언급 분류 샘플 검수
- [ ] **알려진 오류: 박의장** — 경주판관인데 역할이 '의병'으로 표시됨 (CQ1 결과에 영향이 있는지 확인 필요)
- [ ] **진덕여왕릉·보리사마애석불** — 둘 다 '언급'으로 분류됨, CQ5 포함 여부
- [ ] **Site 추출 규칙** — `…사지/사/총` 패턴의 오탐·누락 (삼안총·정사·서사는 이미 제외)
- [ ] **CQ4 석탑→유물 연결** — `MENTIONS_HERITAGE` 제거로 '같은 Site의 유물'로 대체(감은사는 유물이 473 하나라 맞지만 일반성은 약함)
- [ ] **`POSTHUMOUS_CONTEXT` 이름** — 제안일 뿐, 팀과 확정 필요
- [ ] **키(key) 선택** — `heritage_id`(raw `id`) 유지 여부
- [ ] **시대 롤백 여부** — `연대 추정` 15건을 최종 유지할지 (CQ3: 102건 vs 99건)
- [ ] 경계가 애매한 3327(황성동 고분) 시대 분류

### 6-2. 구현 단계 (스타터 노트북 일정 기준)

| 일정 | 작업 | 내용 |
|---|---|---|
| 12/14 | 1. 설계 기록 | 스타터 1절에 온톨로지·결정 사항 옮겨 적기 (`heritage_schema_draft.md` 활용) |
| 12/15 | 2. 정형 칸 적재 | `heritage_schema.cypher` 로 제약·인덱스 생성 → `out/*.csv` 적재 (`MP` 라벨) |
| 12/15 | 3. 그래프 점검 | 노드·관계 수를 CSV 행 수와 대조, CQ1~5 Cypher 결과를 3장 기준값과 비교 |
| 12/16 | 4. 설명문에서 붙이기 | 인물·사건(`RELATED_EVENT`)·참조 관계를 설명문 기반으로 보강 (역할 오류 수정 포함) |
| 12/17 | 5. GraphRAG | 그래프 밖 벡터 검색(`heritage_emb.npy` 내적, k=4) → 청크의 `heritage_id`로 그래프 조회 → 답변 생성 |
| — | 6. 질문 실행 | 공통 질문 5개 + 조별 CQ 5개 실행, 결과 저장 |
| — | 7. 정리 | `MP` 노드만 삭제 |

### 6-3. 주의할 점

- `heritage_schema.cypher` 의 **CQ Cypher는 아직 Neo4j에서 실행해 보지 않았습니다.** 적재 시 오류가 나면 수정이 필요합니다.
- 조별 비교를 위해 **청크·임베딩 파일, 임베딩 모델(`BAAI/bge-m3`, normalize), 벡터 검색 k=4, LLM temperature 0** 은 바꾸지 않습니다 (수업 제공 `_data/README.md`).
- 설명문에서 추정한 값(`_est`)은 정답으로 단정하지 말고 근거(`evidence`)와 함께 확인합니다.
- CQ5(선덕여왕)는 정답 집합이 키워드 언급 건수와 거의 같아서 다중 홉 변별력이 약합니다 — 질문 설계 시 감안.

---

## 7. 작업 규칙

- PR 제목·본문은 **한국어**로 작성합니다. 개발 브랜치에서 작업하고 `main`으로 PR을 보냅니다.
- 설계 문서는 `docs/` 에 둡니다.
- `.env`, `__pycache__/`, `.venv/`, **`_data/`, `out/` (데이터·파생 데이터)** 는 커밋하지 않습니다(`.gitignore`). 노트북은 실행 결과(출력)를 지우고 커밋합니다.
