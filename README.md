# 경주 문화유산 GraphRAG — yun 브랜치

우리 팀 온톨로지(`gyeongju_heritage_schema.ttl`)로 경주 문화유산 그래프를 Neo4j에 만들고,
공통 질문 5개와 역량 질문 5개를 GraphRAG로 답해 보는 코드입니다.

- 이 브랜치는 main과 기록을 공유하지 않는 별도 브랜치입니다. **main에 merge하지 마세요.**
- 원본 데이터와 설명문 문장이 든 파일은 이 저장소에 없습니다. 아래 [준비물](#1-준비물)을 보고 수업 안에서 받으세요.

---

## 파일

| 파일 | 하는 일 |
|---|---|
| `gyeongju_heritage_schema.ttl` | 온톨로지. 노드 7종 · 관계 17종 |
| `load_structured.py` | 원본의 **표 칸**(종목·유형·시대·관리·소유)으로 유산 노드(유형 g·b·m·s 속성 포함)와 관계 4종을 적재 |
| `extract_text.py` | 원본의 **설명문**에서 인물·장소·사건 관계 13종을 뽑아 검증·이름 통일·수동 보정 후 적재 |
| `ask.py` | 질문 → Text2Cypher + 벡터 검색(k=4) + 그래프 확장 → 답 생성. 스타터 노트북 5~6절과 같은 흐름 |
| `docker-compose.yaml` | 이 프로젝트 전용 Neo4j (수업용 DB와 따로) |
| `역량질문.json` | 우리 팀 역량 질문 5개 |
| `.env.example` | `.env` 견본 (키 이름만) |

---

## 1. 준비물

### 프로그램
- Docker Desktop
- Python 3.12 (3.10 이상이면 됨)

```
pip install neo4j python-dotenv langchain-openai langchain-core pydantic sentence-transformers numpy pandas
```

`ask.py`를 처음 돌릴 때 임베딩 모델 `BAAI/bge-m3`(약 2GB)를 내려받습니다. 수업 때 받아 둔 적이 있으면 그대로 씁니다.

### 저장소에 없는 파일 — 수업 안에서 받기

수업 데이터 README 규칙("이 데이터는 수업 안에서만 씁니다 — 외부에 올리지 않습니다")에 따라 GitHub에 올리지 않았습니다.

| 파일 | 어디에 두나 | 비고 |
|---|---|---|
| 수업 데이터 `_data/` 폴더 전체 | 프로젝트 폴더 바로 아래 `_data/` | 수업 배포 자료 (원본 · 청크 · 임베딩 · 공통 질문) |
| `extracted_raw.json` | `결과/` | LLM이 설명문에서 뽑은 원래 결과. 근거로 설명문 문장이 들어 있어 올리지 않음 |

### 같은 그래프를 만드는 LLM 결과 — `결과/` 폴더

| 파일 | 내용 | 어디서 |
|---|---|---|
| `extracted_raw.json` | 설명문에서 뽑은 관계 (근거 문장 포함) | 수업 안에서 받기 |
| `name_maps.json` | 같은 대상의 이름 묶음 (예: 감은사지 → 감은사) | 이 저장소에 있음 |
| `reigns.json` | 왕의 재위 연도 | 이 저장소에 있음 |

세 파일이 모두 있어야 **모두 같은 그래프**가 만들어집니다.
없으면 `extract_text.py`가 LLM을 다시 불러 결과가 조금씩 달라지고, 수동 보정 표가 맞지 않게 됩니다.

폴더 모양:

```
프로젝트 폴더/
├─ _data/                 ← 수업 데이터
├─ 결과/
│   ├─ extracted_raw.json  ← 수업 안에서 받기
│   ├─ name_maps.json      (저장소에 있음)
│   └─ reigns.json         (저장소에 있음)
├─ .env                   ← 직접 만들기 (아래 2단계)
├─ gyeongju_heritage_schema.ttl
├─ load_structured.py
├─ extract_text.py
├─ ask.py
└─ docker-compose.yaml
```

---

## 2. 실행 순서

### ① `.env` 만들기

`.env.example`을 `.env`로 복사하고 값을 채웁니다. **`.env`는 절대 커밋하지 마세요** (`.gitignore`에 들어 있음).

```
OPENAI_API_KEY=자기 키
NEO4J_PASSWORD=정할 비밀번호(8자 이상)
```

### ② Neo4j 켜기

```
docker compose up -d
```

- 브라우저: http://localhost:7475
- 접속 URL `neo4j://localhost:7688` · 계정 `neo4j` · 비밀번호는 `.env`의 `NEO4J_PASSWORD`
- 수업용 DB(7474/7687)와 포트가 다른 **별도 컨테이너**라 수업 그래프와 섞이지 않습니다.
- 끄기: `docker compose stop` (데이터는 남음)

### ③ 그래프 적재

```
python load_structured.py --reset
python extract_text.py --attach-only
```

- `--reset`: 프로젝트 그래프(`:MP` 노드)를 지우고 처음부터 만듭니다.
- `--attach-only`: 저장된 추출 결과(`결과/extracted_raw.json`)로 붙이기만 합니다. **LLM을 부르지 않으니** 몇 번을 돌려도 같은 그래프입니다.
- 옵션 없이 `python extract_text.py`를 돌리면 LLM으로 전체 추출을 다시 합니다(시간·비용 듦, 결과 달라짐). 특별한 이유가 없으면 쓰지 마세요.

### ④ 질문하기

```
python ask.py "불국사가 관리하는 국보는?"          # 질문 하나 — 화면에 출력
python ask.py --common                            # 공통 질문 5개 → 결과/common_results.json
python ask.py --file 역량질문.json --tag cq        # 역량 질문 5개 → 결과/cq_results.json
```

결과 JSON에는 질문마다 답, 만든 Cypher, 그래프 결과, 찾은 문단, 답 생성에 넘긴 자료가 모두 들어 있습니다.

---

## 3. 그래프 구조

모든 노드에 `:MP` 라벨이 함께 붙습니다. Neo4j 브라우저에서 `MATCH (n:MP) RETURN n LIMIT 100`으로 둘러볼 수 있습니다.

### 노드 (적재 후 개수)

| 노드 | 개수 | 출처 |
|---|---|---|
| Heritage (유산) | 358 | 표 칸 |
| Person (인물) | 119 | 설명문 |
| Site (장소) | 103 | 설명문 |
| Organization (기관) | 88 | 표 칸 |
| Event (사건) | 18 | 설명문 |
| Designation (종목) | 12 | 표 칸 |
| Era (시대) | 6 | 표 칸 — 삼국 · 신라 · 통일신라 · 고려 · 조선 · 근대 |

### 유산의 유형 — 노드가 아니라 속성

원문 유형 4칸을 Heritage 속성으로 그대로 넣었습니다(빈칸은 값 없음).

| 속성 | 원문 칸 | 예 |
|---|---|---|
| `g` | 1단 gcodeName | 유물 · 유적건조물 · 기록유산 |
| `b` | 2단 bcodeName | 불교조각 · 무덤 |
| `m` | 3단 mcodeName | 불교 · 왕실무덤 · 석조 |
| `s` | 4단 scodeName | 불상 · 탑 · 고분군 |

같은 이름이 여러 단계에 나오므로(예: '무덤'은 b와 m 모두) 단계를 정해서 거릅니다. 예: 유물 `h.g = '유물'`, 탑 `h.s = '탑'`.

### 관계 17종

**표 칸에서 (`load_structured.py`)** — DESIGNATED_AS · ORIGINATED_IN · MANAGED_BY · OWNED_BY

`ORIGINATED_IN`에는 원문 시대 표기 `source`와, 연대로 시대를 추정했는지 `isEraInferred`(true/false)가 붙습니다.

**설명문에서 (`extract_text.py`)**

| 묶음 | 관계 | 뜻 |
|---|---|---|
| 장소 | REPRESENTS | 유산이 그 장소 전체를 가리킴 (경주 양동마을 → 양동마을, 절터 경주 감은사지 → 감은사) |
| | LOCATED_IN | 유산이 그 장소 안에 있는 일부 (무첨당 → 양동마을, 감은사지 삼층석탑 → 감은사) |
| | EXCAVATED_FROM | 유물이 그 장소에서 출토됨 |
| | FOUND_IN | 유물이 다른 유산(석탑 · 불상) 안에서 발견됨 |
| 인물 | TOMB_OF · COMMEMORATES · BELONGED_TO · RESIDENCE_OF | 무덤 · 기리는 곳 · 유품 · 살았던 집 |
| | FOUNDED_BY · COMPLETED_BY | 세움 · 완성함 |
| | DURING_REIGN_OF | 왕의 재위기에 세워짐(`kind`: 건립 · 창건 · 완성 · 사건 · 창건(설)) |
| 사건 | PARTICIPATED_IN | 인물이 사건에 참여 (인물 → 사건, `role` 속성) |
| | RELATED_TO | 유산이 사건과 관련됨 |

관계마다 `evidenceid`(근거 구절이 든 설명문 청크 id, 예: `…-C02`)가 붙어 있고, 그 구절이 다른 유산의 설명문에서 왔으면 `source_id`에 그 유산 id가 있습니다.
근거 문장 자체는 그래프에 넣지 않았습니다. 적재 후 `결과/extracted_final.json`에서 볼 수 있습니다.

---

## 4. 고칠 때 알아 둘 것

### README 고정 항목은 바꾸지 않습니다

`ask.py`에서 `🔒` 표시가 붙은 부분은 스타터 노트북 🔒 셀을 그대로 옮긴 것입니다.
LLM 설정, 답 생성 프롬프트, Text2Cypher 프롬프트, 임베딩 모델, k=4, LIMIT 50 등이 여기에 해당하며, **모든 조가 똑같이 써야 하므로 바꾸면 안 됩니다.**

조가 바꿀 수 있는 것은 아래뿐입니다.
- 그래프 설계 — TTL과 두 적재 스크립트
- `ask.py`의 `✏️` 부분 — `SCHEMA_NOTES`(그래프 사용 설명), `EXAMPLES`(예문 3개까지, 공통·역량 질문 자체는 넣지 않음), `EXPAND_CYPHER`(그래프 확장)

### 그래프 관계를 고치려면

LLM 추출을 다시 하지 말고 `extract_text.py`의 **수동 보정 표**를 고친 뒤 ③을 다시 돌리세요.

| 표 | 용도 |
|---|---|
| `DROP_TRIPLES` | 잘못 뽑힌 연결 지우기 (유산 id, 관계, 대상) |
| `MANUAL_TRIPLES` | 빠진 연결 직접 넣기 — 근거 구절이 설명문에 그대로 있어야 통과 |
| `REPRESENTS` | 장소 전체를 가리키는 유산 → 장소 |
| `AREA_MEMBERS` | 넓은 지역 유산의 설명문이 이름을 든 유산 → 그 지역 장소 |
| `MENTION_RECLASS` | 관계 종류 바꾸기 (유품 · 살았던 집) |

결과로 실제 붙은 트리플은 `결과/extracted_final.json`에서 확인할 수 있습니다.
