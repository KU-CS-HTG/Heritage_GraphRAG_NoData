# Heritage_GraphRAG — 경주 문화유산 GraphRAG (KU-CS-HTG)

경주시 국가유산 358건으로 **지식그래프(Neo4j) + GraphRAG**를 만드는 미니프로젝트 저장소입니다.
우리 조의 관점은 **국립경주박물관 큐레이터**가 특별전을 기획할 때 던질 법한 질문에 답하는 그래프입니다.

> 이 README는 (1) 지금까지 구현한 것, (2) 팀원이 확인·결정해야 할 것, (3) 앞으로 할 일을 정리합니다. 최종 갱신 2026-12-17.
> 데이터는 수업 안에서만 쓰므로 외부에 올리지 않습니다. `.env`(API 키)는 절대 커밋하지 않습니다(`.gitignore`에 등록됨).

---

## 1. 한눈에 보기

> **현재 기준은 `Team_GraphRAG/` 폴더입니다.** 팀 TTL(`Team_GraphRAG/gyeongju_heritage_schema.ttl`, 관계 19종)에 맞춰 전처리·적재·검증·설정을 모두 고친 것입니다.
> 저장소 맨 위의 `heritage_*.py`는 TTL 이전 설계(관계 15종, `MENTIONS_PERSON` 포함)이며 비교·참고용으로 남겨 두었습니다.

```
CQ 정의 → 전처리(CSV) → 온톨로지(TTL) → Neo4j 적재 → 질의 검증 → GraphRAG 실행 → 판정·정리
 ✅        ✅              ✅              ✅            ✅           🔄 진행 중        ⬜
```

| 단계 | 상태 | 산출물 |
|---|---|---|
| 역량 질문(CQ) 설계 | ✅ | 이 README 3장 |
| 전처리 (JSON → 노드·관계 CSV) | ✅ | `Team_GraphRAG/heritage_preprocess.py` |
| 스키마(TTL) 점검 | ✅ | `Team_GraphRAG/ttl_check.py` (노드 속성·관계 19종 일치) |
| Neo4j 적재 + 질의 검증 | ✅ | `heritage_load.py`, `heritage_verify.py` (공통 5 + 역량 5 + 예문·확장 모두 통과, 로컬 실행) |
| GraphRAG 실행(노트북) | 🔄 | `heritage_graphrag_config.py`의 `SCHEMA_NOTES`·`EXAMPLES`·`EXPAND_CYPHER`를 노트북에 넣어 실행, 답변 판정 중 |
| 숨은 질문 | ⬜ | 12/18(금) 오전 공개. 공개 후에는 설계·적재·예문을 바꾸지 않는다 |

---

## 2. 저장소 구조

```
Heritage_GraphRAG/
├── Team_GraphRAG/                  # ★ 현재 기준 — TTL(관계 19종) 구현
│   ├── gyeongju_heritage_schema.ttl   # 팀 합의 스키마
│   ├── heritage_preprocess.py      # 전처리: raw JSON → TTL 이름의 CSV
│   ├── heritage_load.py            # CSV → Neo4j 적재 (MP 라벨, 유산 키 id, 적재 후 수 대조)
│   ├── ttl_check.py                # TTL ↔ 적재 코드·CSV 열 점검
│   ├── heritage_baseline.py        # 질문별 기준값 계산
│   ├── heritage_verify.py          # 질문별 Cypher를 Neo4j에서 실행해 기준값과 대조
│   ├── heritage_graphrag_config.py # 노트북 5단계: SCHEMA_NOTES · EXAMPLES · EXPAND_CYPHER · OUR_CQ
│   ├── heritage_check_results.py   # 노트북 결과 JSON을 기대 키워드와 대조
│   └── README.md                   # 이 폴더 사용법과 판단한 것
├── heritage_*.py · kg_helpers.py   # TTL 이전 설계(관계 15종) — 참고용
├── heritage_ontology.ttl           # TTL 이전 온톨로지 — 참고용
├── 11_경주문화유산_스키마설계.ipynb     # 스키마 설계 과정 노트북
├── 미니프로젝트_스타터_수정본.ipynb     # 스타터 노트북 사본(결과는 지우고 커밋, .gitignore에 걸려 있음)
├── docs/                           # 설계 기록(TTL 이전 기준): heritage_schema_draft.md · implementation_plan.md · team_briefing.md
├── _data/                          # 수업 제공 데이터 — ⚠️ 저장소에 없음(.gitignore)
└── out/                            # 전처리 결과 CSV — ⚠️ 저장소에 없음(.gitignore)
```

- **`yun` 브랜치**는 같은 TTL로 만든 별도 구현입니다(설명문을 LLM으로 추출). `main`과 기록을 공유하지 않으므로 합치지 않습니다. 두 구현의 차이는 8장을 보세요.
- **이 저장소에는 데이터(`_data/`)와 전처리 결과(`out/`)가 없습니다.** 프로젝트 방침상 올리지 않습니다.

---

## 3. 우리 조의 역량 질문(CQ) 5개

공통 질문 5개(C01~C05, 수업 제공)와 별개로, 큐레이터 관점의 조별 질문입니다. 기준값은 `Team_GraphRAG`로 전처리한 CSV에서 센 값이며, Neo4j 질의 결과와 일치함을 확인했습니다.

| # | 유형 | 질문 | 기준값 (TTL 기준) |
|---|---|---|---|
| Q01 | 다중 홉 | 임진왜란·정유재란 때 의병으로 활동한 인물을 조명하는 특별전을 연다. 인물마다 관련된 유산은 무엇이며, 그 종목은 각각 무엇인가? | 의병 인물 **9명**(권응수·박의장은 연결 유산 없음), 연결 유산 **11건**·인물 7명: 김호(월암종택) · 최계종(육의당) · 최진립(충의당·최진립전적및유품·용산서원·신도비·정려비) · 최봉천 · 이방린 · 권복흥 · 김석견 |
| Q02 | 다중 홉 | 신라 고분 출토 유물 특별전을 연다. 천마총·금관총·미추왕릉 지구에서 출토된 유물을 출토지별로 묶어 종목과 관리기관을 알려줘. | 천마총 **10** · 금관총 **2** · 미추왕릉 지구 **8**, 모두 국립경주박물관 (`EXCAVATED_FROM`) |
| Q03 | 집계 | 통일신라 특별전의 출품 협의 대상을 정리하려 한다. 시대가 통일신라인 유물(유형 분류 '유물')을 관리기관별로 묶어 종목별 건수와 합계를 알려 주고, 경주시가 아닌 기관이 관리하는 유물은 명칭도 알려줘. | 합계 **25건**: 경주시 15 · 국립경주박물관 7 · 불국사 2 · 불국사박물관 1. 경주시 외 기관 10건(이 중 안압지 출토 금동판 불상은 `eraBasis` '연대 추정'이라 원문만 세면 24건) |
| Q04 | 다중 홉 | 문무왕이 건립을 시작하고 신문왕이 완성한 사찰을 주제로 호국 사찰 특별전을 연다. 그 사찰은 무엇이고, 사찰 석탑에서 발견된 유물은 무엇이며, 석탑과 유물은 각각 어느 기관이 관리하는가? | 감은사 → 석탑(343, 관리 **경주시**) ← `FOUND_IN` ← 사리장엄구(473, 관리 **국립경주박물관**) |
| Q05 | 국소 사실 | 신라 최초의 여왕 선덕여왕을 주제로 특별전을 연다. 선덕여왕 재위기 때 건립, 창건, 완성된 문화유산들에는 무엇이 있는지 알려줘. | **11건**(분황사 모전석탑·첨성대·기림사 계열 5건·황룡사지[건립 643·완성 645]·흥륜사지·분황사지·분황사 당간지주) + 절(Site) 기림사·분황사·흥륜사 |

공통 질문 기준값: C01 **136**건 · C02 **8**건 · C03 **12**건 · C04 **8**건(전용 관계로는 3건, 나머지는 `body CONTAINS '김유신'`) · C05 통일신라 **102**건(탑 26).

---

## 4. 구현한 것 (`Team_GraphRAG/`)

### 4-1. 전처리 — `heritage_preprocess.py`

`heritage_raw.json` → TTL 이름의 CSV 24종. **규칙 기반**이며 LLM을 쓰지 않습니다(같은 입력은 항상 같은 그래프).

```bash
cd Team_GraphRAG
python heritage_preprocess.py ../_data/heritage_raw.json out
```

| CSV | 내용 | 행 수 |
|---|---|---|
| `heritages` | 유산 (TTL 속성 이름: `name`·`lat`·`lon`·`body`·`eraRaw`·`eraBasis`·`madeYear`·`displayName`·`aliases`) | 358 |
| `kinds` / `types` / `organizations` / `eras` | 종목 / 유형(`path`·`name`, 가장 깊은 단계만 노드) / 기관 / 시대(삼국·신라·통일신라·고려·조선·근대) | 12 / 91 / 88 / 6 |
| `sites` | 사찰·고분·지구·서원·향교·암자·왕릉·마을 등(이름 패턴 + 사전 `SITE_EXTRA`) | 43 |
| `persons` / `events` | 인물(왕은 `reignStart`·`reignEnd`) / 사건 — 사전 기반 | 72 / 5 |
| `heritage_represents_site` / `heritage_site` | 유산 이름이 곧 그 장소(대표) / 그 밖의 소속 (`REPRESENTS_SITE`·`PART_OF_SITE`) | 21 / 81 |
| `heritage_excavated` / `heritage_found_in` | 유물의 출토지(`findspotRaw`·`part`·`evidence`) / 석탑 안에서 발견 | 28 / 2 |
| `heritage_commemorates` · `_relic_of` · `_residence_of` | 기림 / 유품 / 살았던 집 | 17 / 1 / 3 |
| `heritage_tomb_of` · `_founded_by` · `_completed_by` | 무덤 / 건립 시작 / 완성 | 30 / 5 / 3 |
| `reign_context` | 재위기 연결(Heritage·Site 출발, `kind`: 창건·건립·완성·사건, `year`) | 17 |
| `heritage_posthumous` · `person_event` · `heritage_event` | 사후 연결 / 인물→사건 / 유산→사건 | 2 / 14 / 16 |
| `heritage_owner` | 유산 ↔ 소유자 | 358 |

**설명문에서 규칙으로 뽑은 관계에는 근거 문장(`evidence`)이 붙습니다.** 사람이 설명문 근거를 확인해 정한 인물-유산 관계는 `REL_CONFIRMED`에 있습니다(월암종택·충의당·재매정 `RESIDENCE_OF`, 최진립 유품 `RELIC_OF`, 육의당 `FOUNDED_BY`).

### 4-2. 스키마(TTL)와 핵심 설계 결정

**클래스 8개** — Heritage, Designation, HeritageType, Organization, Era, Site, Person, Event (Chunk·Activity는 팀 회의에서 제외).

**관계 19종**
- 표 칸: `HAS_DESIGNATION` · `OF_TYPE` · `FROM_ERA` · `MANAGED_BY` · `OWNED_BY`
- 장소: `REPRESENTS_SITE` · `PART_OF_SITE` · `EXCAVATED_FROM` · `FOUND_IN`
- 인물: `COMMEMORATES` · `RELIC_OF` · `RESIDENCE_OF` · `TOMB_OF` · `FOUNDED_BY` · `COMPLETED_BY` · `REIGN_CONTEXT` · `POSTHUMOUS_CONTEXT`
- 사건: `PARTICIPATED_IN` · `RELATED_EVENT`

| 결정 | 내용 |
|---|---|
| `MENTIONS_PERSON` 없음 | 이름만 스쳐 나오는 유산은 전용 관계 또는 `body CONTAINS`로 찾는다(C04) |
| 장소 관계는 하나만 | 유산 이름이 곧 장소면 `REPRESENTS_SITE`, 무덤·지구·월지 출토 유물이면 `EXCAVATED_FROM`, 나머지는 `PART_OF_SITE`. 대표 판정은 `site_role()`(앞의 '경주'·공백을 뺀 이름이 Site 이름 또는 '○○ 지구'에서 '지구'를 뗀 이름과 같으면 대표, 종목은 보지 않음) |
| 넓은 지역은 Site가 아님 | 남산·낭산·대릉원·지명(○○동)·문중은 Site로 만들지 않고 이름·본문 글자 검색으로 푼다 |
| 유형 | `path`(1~4단을 `>`로 이음)로 상위 분류를 거른다. `level`은 TTL에 없음 |
| 시대 6노드 + 원문 보존 | `eraRaw`(원문) · `eraBasis`(`원문` / `연대 추정`). 연대 추정 15건은 `ERA_INFERRED`(롤백: `--no-infer-era`) |
| `REIGN_CONTEXT` | `kind`는 창건·건립·완성·사건. 재위기 판정은 선덕여왕(632~647)만. 완성·완공은 재위기 안의 연도가 있을 때 `완성` |
| `COMPLETED_BY` 없음 ≠ 같은 왕이 완성 | 설명문이 완성한 사람을 말하지 않은 것일 뿐이다. 재위기 질문은 `REIGN_CONTEXT`로 푼다 |
| Chunk는 그래프 밖 | 설명문 조각·임베딩은 스키마에서 제외하고 `heritage_id`로만 그래프와 연결(검색은 수업 제공 임베딩, k=4) |

TTL에 없는 확장은 `Heritage.no`(목록 번호) 하나뿐입니다.

### 4-3. 검증

```bash
python ttl_check.py out                 # TTL ↔ 적재 코드·CSV 열 (rdflib 필요)
python heritage_baseline.py out ../_data/heritage_raw.json
python heritage_load.py out --reset     # 우리 조(MP) 노드만 지우고 다시 적재, 적재 후 건수 대조
python heritage_verify.py out           # 질문별 Cypher 실행 → 기준값 대조 + 예문·그래프 확장 점검
```

---

## 5. 시작하기 (팀원용)

```bash
git clone https://github.com/KU-CS-HTG/Heritage_GraphRAG_NoData.git
cd Heritage_GraphRAG_NoData && git checkout taegyu
python -m venv .venv && .venv\Scripts\activate         # macOS·Linux: source .venv/bin/activate
python -m pip install pandas numpy neo4j rdflib python-dotenv

# 수업 제공 데이터를 받아 `_data/` 폴더에 둔다 (heritage_raw.json 등 — 저장소에 없음)
cd Team_GraphRAG
python heritage_preprocess.py ../_data/heritage_raw.json out
python ttl_check.py out
```

- `.env`(`OPENAI_API_KEY`, `NEO4J_PASSWORD`, `NEO4J_URI`)는 개인 PC에만 두고 **절대 커밋하지 않습니다**.
- 우리 조가 만드는 Neo4j 노드에는 **`MP` 라벨**을 함께 붙입니다(수업 그래프와 같은 DB 공유). 정리할 때는 `MP` 노드만 삭제합니다(`heritage_load.py --reset`).
- 패키지는 `python -m pip`로 설치해야 지금 쓰는 가상환경에 들어갑니다.

---

## 6. 앞으로 할 일

### 6-1. 팀 확인·결정이 필요한 것

- [ ] **TTL을 한 벌로 합치기** — `yun` 브랜치 TTL과 `Team_GraphRAG`의 TTL이 서로 다르게 고쳐져 있다(`gh:kind`: yun은 `창건(설)` 포함, 우리는 `완성` 추가 / `REPRESENTS_SITE` 설명 / `PART_OF_SITE`의 `source_id`).
- [ ] **통합 결정안 투표(D1~D10, A1~A4)** — 결과에 따라 `REIGN_CONTEXT` 확대(`REIGNS`), 장소 관계 규칙, 미추왕릉 연결 대상(우리: 미추왕릉 지구, yun: 대릉원)을 고친다.
- [ ] **Q05 기림사 계열 5건·분황사 당간지주** — 사찰 창건 기록이 선덕여왕 재위기라 잡히지만 유산 자체는 조선·통일신라시대. 포함할지.
- [ ] **인물 사전(72명) 누락** — 설총·김대성 등 사전에 없는 인물은 노드가 되지 않는다(질문은 글자 검색으로 풀어야 함).
- [ ] **시대 '연대 추정' 15건** — 유지할지(통일신라 102건 vs 원문만 99건). 경계가 애매한 황성동 고분(3327)·용강동 고분(3313) 포함.
- [ ] **육의당(별장) → 최계종을 `FOUNDED_BY`로 둔 것**, `displayName` 해석, `reignStart`·`reignEnd`(일반 지식) 확정.
- [ ] **Site 기준** — 서원·향교·암자·왕릉·마을을 Site로 인정한 13곳(`SITE_EXTRA`), 지역 Site를 만들지 않는 방침.
- [ ] **알려진 오탐** — 규칙이 추정한 역할 일부(예: 김유신묘의 문무왕 '건립·창건')는 질의에 쓰이지 않지만 검수 필요(루트 파이프라인의 `MENTIONS_PERSON` 설명 참고).

### 6-2. 일정

| 일정 | 작업 |
|---|---|
| 12/16 | 세 갈래(`taegyu` · `yun` · TTL) 비교, 통합 결정안 작성 |
| 12/17 | 투표·결정 → 결과 반영 → 재적재·검증 → 노트북으로 공통·역량 질문 실행·판정 |
| 12/18 오전 | 숨은 질문 공개. **설계·적재·예문 동결** |
| 12/18 | 숨은 질문 실행 → 조별 비교 → 회고 |

### 6-3. 주의할 점

- 조별 비교를 위해 **청크·임베딩 파일, 임베딩 모델(`BAAI/bge-m3`, normalize), 벡터 검색 k=4, LLM temperature 0**은 바꾸지 않습니다.
- 규칙으로 추정한 값은 정답으로 단정하지 말고 근거(`evidence`)와 함께 확인합니다.
- 노션 안내문의 규칙: 숨은 질문을 받은 뒤에는 설계·적재·예문을 바꾸지 않습니다. 예문(최대 3개)에는 공통·역량 질문을 넣지 않습니다.

---

## 7. 작업 규칙

- 개발 브랜치(`taegyu`)에서 작업하고 `main`으로 PR을 보냅니다. PR 제목·본문은 **한국어**로 작성합니다. `yun` 브랜치는 `main`과 합치지 않습니다.
- 설계 기록은 `docs/`에 둡니다(현재 문서는 TTL 이전 설계 기준이라, 최신 내용은 `Team_GraphRAG/README.md`와 이 README를 따릅니다).
- `.env`, `__pycache__/`, `.venv/`, **`_data/`, `out/` (데이터·파생 데이터), `결과/`** 는 커밋하지 않습니다(`.gitignore`). 노트북은 실행 결과(출력)를 지우고 커밋합니다.

---

## 8. 다른 구현과의 비교 (`yun` 브랜치)

같은 TTL(라벨 8종·관계 19종)을 쓰지만 설명문에서 인물·장소·사건을 뽑는 방식이 다릅니다.

| | `taegyu` (`Team_GraphRAG`) | `yun` |
|---|---|---|
| 설명문 추출 | 규칙·사전(LLM 없음), 재현 가능 | LLM 추출 + 근거 검증 + 이름 통일 + 수동 보정 표 |
| 인물 · 사건 · 장소 | 72 · 5 · 43 | 122 · 18 · 108 |
| 넓은 지역(남산·낭산) | Site를 만들지 않음 | 지역 Site를 만들고 `AREA_MEMBERS`로 연결 |
| 대표/일부 구분 | 이름 일치 규칙(`site_role`) | LLM 판단 + 수동 `REPRESENTS` 표 |
| 검증 도구 | 기준값·질의 대조·TTL 점검 | 추출 단계의 근거 검증 |
| GraphRAG 실행 | 설정 파일 + 노트북 | `ask.py` |
