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
├── heritage_ontology.ttl           # 온톨로지 (클래스 8 · 객체속성 9 · 데이터속성 24)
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

| # | 질문 | 기준값 (전처리 검증) |
|---|---|---|
| CQ1 | 임진왜란·정유재란 때 경주에서 의병으로 활동한 인물을 조명하는 특별전 — 관련된 경주의 유산은 무엇이고 모두 몇 건인가? | **8건** (4836, 7738, 7743, 7755, 10727, 13819, 13939, 14045) |
| CQ2 | 천마총·금관총 출토 유물 중 국립경주박물관 관리 유산은 무엇이며, 출토지별·유형별로 몇 건인가? | 천마총 **10**(장신구 7·동물화 1·석공예 1·청동용구 1), 금관총 **2**(장신구 2) |
| CQ3 | 통일신라 시대 모든 문화유산을 종목별로 분류했을 때 종목별 개수는 각각 몇 개인가? | 합계 **102건**: 보물 43·사적 34·국보 18·시도유형 5·문화유산자료 2 (연대 추정 3건 롤백 시 99건) |
| CQ4 | 문무왕이 건립을 시작하고 신문왕이 완성한 사찰은? 그 석탑에서 발견된 유물과 관리기관은? | 감은사 → 감은사지 동·서 삼층석탑(343) → 사리장엄구(473) → 국립경주박물관 |
| CQ5 | 선덕여왕 특별전 — 재위기 사건·업적 유산을 선정하고 각 유산이 선덕여왕과 어떻게 연결되는지 | **20건** (건립·창건 11, 능묘 3, 유언 2, 언급 2, 사건 2, 기록·문화 1) |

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
| `sites` | 사찰·고분 등 장소(사지/사/총) | 29 |
| `persons` / `events` | 인물 / 사건 (사전 기반) | 72 / 3 |
| `heritage_site` | 유산 ↔ 장소 | 77 |
| `heritage_owner` | 유산 ↔ 소유자(관리기관과 같은 Organization 노드) | 확인 필요(전처리 재실행 후 기록) |
| `heritage_person` | 유산 ↔ 인물 언급 (역할 추정 포함) | 306 |
| `heritage_event` | 유산 ↔ 사건 (같은 문장에 인물·사건 동시 등장, 역할 추정 포함) | 확인 필요(전처리 재실행 후 기록) |
| `heritage_ref` | 유산 ↔ 유산 언급 | 36 |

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

**관계 9개**: `HAS_DESIGNATION`, `OF_TYPE`, `MANAGED_BY`, `OWNED_BY`, `FROM_ERA`, `PART_OF_SITE`, `MENTIONS_PERSON`,
`MENTIONS_HERITAGE`, `RELATED_EVENT`

#### 팀이 합의한 핵심 설계 결정

| 결정 | 내용 | 이유 |
|---|---|---|
| **Activity 제외 → `RELATED_EVENT`** | 인물–사건–유산–역할 묶음을 `Heritage-[:RELATED_EVENT {role_est, evidence}]->Event` 관계로 대체 | 같은 문장에 인물·사건이 함께 나온 유산만 사건과 잇는다. 인물→사건만 직접 잇는 방식은 CQ1이 8건이 아닌 12건이 됨 |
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

### 6-1. 팀 확인·결정이 필요한 것 (자세한 내용: `docs/heritage_schema_draft.md` 6장)

- [ ] **인물 사전 누락 점검** — 사전(72명)에 없는 인물이 설명문에 있는지
- [ ] **역할 규칙 정확도** — 건립·창건/완성/능묘/유언/언급 분류 샘플 검수
- [ ] **알려진 오류: 박의장** — 경주판관인데 역할이 '의병'으로 표시됨 (CQ1 결과에 영향이 있는지 확인 필요)
- [ ] **진덕여왕릉·보리사마애석불** — 둘 다 '언급'으로 분류됨, CQ5 포함 여부
- [ ] **Site 추출 규칙** — `…사지/사/총` 패턴의 오탐·누락 (삼안총·정사·서사는 이미 제외)
- [ ] **CQ4의 이름 문자열 의존** — 감은사 연결이 이름 일치에 기대고 있음
- [ ] **관계 이름** — 다른 팀원 설계와 맞출지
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
