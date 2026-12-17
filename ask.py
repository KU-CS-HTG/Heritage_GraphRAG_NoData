"""
경주 문화유산 GraphRAG — 스타터 노트북 5~6절과 같은 흐름을 스크립트로 돌린다

  python ask.py "불국사가 관리하는 국보는?"     # 질문 하나 — 화면에 출력
  python ask.py --common                       # 공통 질문 5개 → 결과/common_results.json
  python ask.py --file 질문.json --tag mine     # [{id, question}, ...] 묶음 → 결과/mine_results.json

흐름(스타터 그대로): 질문 → ① Text2Cypher(우리 스키마 + 보충 설명 + 예문) ② 벡터 검색 k=4 → 그래프 확장
                    → 🔒 같은 답 생성기(ANSWER_SYSTEM · build_context)

🔒 = 바꾸지 않는 부분 : README '모든 조가 똑같이 쓰는 것' · 스타터 🔒 셀을 그대로 옮긴 부분
✏️ = 조가 바꾸는 부분: SCHEMA_NOTES · EXAMPLES(3개까지) · EXPAND_CYPHER
그래프만 스타터와 달리 이 프로젝트 전용 컨테이너(bolt://localhost:7688)에 있다.
"""
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from dotenv import load_dotenv

BASE = Path(__file__).parent
load_dotenv(BASE / ".env")

# 🔒 데이터 읽기 — _data 파일은 읽기만 한다
DATA = BASE / "_data"
OUT = BASE / "결과"
OUT.mkdir(exist_ok=True)
chunks = json.loads((DATA / "heritage_chunks.json").read_text(encoding="utf-8"))
EMB = np.load(DATA / "heritage_emb.npy")
EMB_IDS = json.loads((DATA / "heritage_emb_ids.json").read_text(encoding="utf-8"))
COMMON = json.loads((DATA / "common_questions.json").read_text(encoding="utf-8"))
assert len(EMB_IDS) == len(chunks) == EMB.shape[0]
CHUNK = {c["chunk_id"]: c for c in chunks}

# Neo4j 접속 · 도우미(스타터 q와 같다). 주소만 이 프로젝트 전용 컨테이너
from neo4j import GraphDatabase, READ_ACCESS

NEO4J_URI = os.environ.get("GYEONGJU_NEO4J_URI", "bolt://localhost:7688")
driver = GraphDatabase.driver(NEO4J_URI, auth=("neo4j", os.environ["NEO4J_PASSWORD"]))


def q(cypher: str, **params) -> pd.DataFrame:
    """Cypher 한 줄 → 표"""
    records, _, _ = driver.execute_query(cypher, **params)
    return pd.DataFrame([r.data() for r in records])


# 🔒 우리 조 그래프(MP 노드)의 스키마를 그래프에서 직접 읽는다
LABELS = "reduce(s = '', l IN [x IN labels({v}) WHERE x <> 'MP'] | s + ':' + l)"   # MP를 뺀 라벨 묶음 → ':Heritage'

def graph_schema() -> str:
    nodes = q(f"""
        MATCH (n:MP)
        WITH {LABELS.format(v="n")} AS label, n
        UNWIND keys(n) AS k
        RETURN label, k AS prop, count(*) AS n, collect(DISTINCT n[k])[..3] AS examples
        ORDER BY label, n DESC
    """)
    rels = q(f"""
        MATCH (a:MP)-[r]->(b:MP)
        RETURN {LABELS.format(v="a")} AS src, type(r) AS rel, {LABELS.format(v="b")} AS dst,
               count(*) AS n, collect(DISTINCT keys(r)) AS keysets
        ORDER BY n DESC
    """)
    lines = ["노드(라벨 · 프로퍼티 · 값 예)"]
    if len(nodes):
        for label, g in nodes.groupby("label", sort=False):
            props = ", ".join(f"{r.prop} 예: {' | '.join(str(e)[:30] for e in r.examples)}" for r in g.itertuples())
            lines.append(f"- ({label}) {{{props}}}")
    lines.append("관계")
    if len(rels):
        for r in rels.itertuples():
            props = sorted({k for ks in r.keysets for k in ks})
            extra = f" {{{', '.join(props)}}}" if props else ""
            lines.append(f"- ({r.src})-[:{r.rel}{extra}]->({r.dst})  {r.n}개")
    return "\n".join(lines)


def graph_stats() -> dict:
    labels = q("MATCH (n:MP) UNWIND labels(n) AS l WITH l WHERE l <> 'MP' RETURN l, count(*) AS n ORDER BY n DESC")
    types = q("MATCH (:MP)-[r]->(:MP) RETURN type(r) AS t, count(*) AS n ORDER BY n DESC")
    return {
        "노드": int(q("MATCH (n:MP) RETURN count(n) AS n").iloc[0, 0]),
        "관계": int(q("MATCH (:MP)-[r]->(:MP) RETURN count(r) AS n").iloc[0, 0]),
        "라벨별": dict(zip(labels["l"], labels["n"].astype(int))) if len(labels) else {},
        "관계 타입별": dict(zip(types["t"], types["n"].astype(int))) if len(types) else {},
    }


# 🔒 LLM — 모든 조 같은 모델 · 같은 설정
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

llm = ChatOpenAI(model="gpt-6-luna", reasoning_effort="none", temperature=0)


# 🔒 5-1. 벡터 검색 — 미리 계산한 임베딩, 질문도 같은 모델 · 같은 설정
hub = Path(os.environ.get("HF_HUB_CACHE") or Path(os.environ.get("HF_HOME", Path.home() / ".cache" / "huggingface")) / "hub")
if list((hub / "models--BAAI--bge-m3").glob("snapshots/*/config.json")):   # 받아 둔 모델이 있으면 허브 확인을 건너뛴다
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
from sentence_transformers import SentenceTransformer

embedder = SentenceTransformer("BAAI/bge-m3")
K = 4

def vector_search(question: str, k: int = K) -> list[dict]:
    qv = embedder.encode(question, normalize_embeddings=True)
    sims = EMB @ qv
    out = []
    for i in np.argsort(-sims)[:k]:
        c = CHUNK[EMB_IDS[i]]
        out.append({**c, "score": round(float(sims[i]), 3)})
    return out


# ✏️ 5-2. 그래프 확장 — 벡터가 찾은 유산(id 목록)에서 우리 그래프를 따라 넓힌다(지금은 스타터 기본값)
EXPAND_CYPHER = """
MATCH (h:MP) WHERE h.id IN $ids
OPTIONAL MATCH (h)-[r]-(n:MP)
WITH h, type(r) AS rel, n
RETURN h.id AS id, h.name AS heritage,
       collect(DISTINCT rel + ' → ' + coalesce(n.name, n.id, ''))[..15] AS links
"""

def graph_expand(heritage_ids: list[str]) -> pd.DataFrame:
    return q(EXPAND_CYPHER, ids=list(dict.fromkeys(heritage_ids)))


# ✏️ 5-3. Text2Cypher에 줄 보충 설명과 예문
SCHEMA_NOTES = """
- 그래프의 유산(Heritage) 358건은 모두 경상북도 경주시의 유산이다. '경주 유산'이라고 물어도 이름에 '경주'가 있는지로 거르지 않는다.
- '종목'은 지정 종목(Designation: 국보, 보물, 사적 …)을 뜻한다. 유형 분류(Heritage 속성 g · b · m · s)와 다르다. '종목별'로 세라고 하면 Designation.name으로 묶는다.
- Heritage.name은 공식 명칭이다(예: '경주 첨성대', '경주 불국사 다보탑'). Heritage.chunkId는 이 유산 설명문을 나눈 청크의 id 목록이다(예: ['…-C01', '…-C02']). 묻지 않으면 결과로 돌려주지 않는다.
- 한 유산에 관리기관 · 장소 · 인물이 여러 개 붙을 수 있다. 유산 목록은 collect(DISTINCT ...)로 묶으면 유산 하나가 한 행이 된다.
- Person(인물) · Site(장소: 사찰·절터·무덤·출토지·박물관) · Event(사건: 전쟁·난·침입)는 설명문에서 LLM이 뽑아 붙인 노드다.
  설명문에서 붙인 관계에는 evidenceid(근거 구절이 든 설명문 청크의 id, 예: '…-C02')가 있다. 근거 문장 자체는 그래프에 없다. 답의 근거를 보이려면 r.evidenceid를 함께 돌려준다.
  인물과 이어진 관계는 뜻이 다르다: TOMB_OF(무덤의 주인) · COMMEMORATES(기리는 곳) · FOUNDED_BY(건립 시작) · COMPLETED_BY(완성)
  · DURING_REIGN_OF(그 왕의 재위기의 것, r.kind · r.year)
  · BELONGED_TO(그 인물의 유품) · RESIDENCE_OF(그 인물이 살았던 집·집터).
  '건립을 시작한' 인물은 FOUNDED_BY, '완성한' 인물은 COMPLETED_BY로 찾는다. DURING_REIGN_OF의 kind로 찾지 않는다.
- '○○와 관련된 유산'처럼 관계 종류를 정하지 않은 질문은 세 길을 모두 찾는다:
  ① 유산에서 인물로 바로 가는 관계 (h:Heritage)-[r]->(p:Person) — 관계 타입을 열어 두고 type(r)을 함께 돌려준다
  ② 사건을 거치는 길 (h)-[:RELATED_TO]->(e:Event)<-[:PARTICIPATED_IN]-(p) — 예: 경주 명활성 → 비담의 난 ← 김유신(평정)
  ③ 같은 절을 거치는 길 (h)-[:LOCATED_IN|REPRESENTS]->(s:Site)<-[:LOCATED_IN|REPRESENTS]-(:Heritage)-[:FOUNDED_BY|COMPLETED_BY]->(p) — 예: 원원사지 석탑 → 원원사 ← 원원사지 → 김유신
  WHERE EXISTS { ① } OR EXISTS { ② } OR EXISTS { ③ }로 유산을 고르고 OPTIONAL MATCH로 각 길의 관계 · 사건 · 장소를 붙인다.
  ③ 같은 절을 거치는 길은 왕이 아닌 인물(장군 · 승려 등)에도 쓴다. 장소의 DURING_REIGN_OF 길은 왕일 때 더하는 길이고 ①②③을 대신하지 않는다.
- Person.name은 통일한 이름이다(왕은 '선덕여왕', '문무왕', '태종무열왕' 형식, 조선 왕은 '세종', '영조'). 다른 표기는 Person.aliases에 있다.
  왕은 reignStart · reignEnd(재위 연도, LLM 일반 지식)가 있다.
- Site는 앞의 '경주'를 뺀 이름이다(예: '불국사', '분황사', '황남대총', '미추왕릉 지구', '국립경주박물관'). Site에서 왕으로 가는 DURING_REIGN_OF도 있다(예: 분황사 → 선덕여왕).
- PARTICIPATED_IN은 Person → Event다(예: 최진립 → 임진왜란, r.role '의병'). 사건에 참여한 인물과 이어진 유산은 (h:Heritage)-[]->(p:Person)-[:PARTICIPATED_IN]->(e:Event)로 찾는다.
- 그래프에는 설명문 원문이 없다. Heritage.chunkId는 청크 id만 담으므로 인물 · 사건 이름을 CONTAINS로 찾는 데 쓰지 않는다.
- 사찰 · 마을 · 유적은 Site 노드다. 유산과 장소의 관계는 두 가지다:
  LOCATED_IN = 장소 '안에 있는 일부'(석탑 · 불상 · 건물 · 고택), REPRESENTS = 장소 '전체'를 지정한 유산(절터 '경주 ○○사지', '경주 양동마을', '경주 남산 일원').
  예: 경주 감은사지 -REPRESENTS→ 감은사 ←LOCATED_IN- 경주 감은사지 동·서 삼층석탑.
  · 장소 '안에 있는' 유산(목록 · 개수 · 종목별)은 LOCATED_IN만 쓴다 — 장소 전체를 지정한 유산은 그 안의 유산이 아니다(예: 양동마을에 있는 유산에 '경주 양동마을'은 들지 않는다).
  · 장소 '자체'의 종목 · 관리기관 · 시대는 (h:Heritage)-[:REPRESENTS]->(s)의 h에서 본다(예: 양동마을의 종목 → 경주 양동마을의 Designation).
  · 장소를 거쳐 다른 유산으로 건너갈 때는 양쪽 모두 두 관계를 쓴다 —
    (a:Heritage)-[:LOCATED_IN|REPRESENTS]->(s:Site)<-[:LOCATED_IN|REPRESENTS]-(b:Heritage) WHERE a <> b.
    사찰의 건립 · 창건 정보(FOUNDED_BY · COMPLETED_BY · DURING_REIGN_OF)는 절터 유산이나 Site에 붙어 있고 석탑에는 없을 수 있으므로 절터 → 석탑, 석탑 → 절터는 이렇게 건너간다.
  유물이 어느 석탑에서 발견되었는지는 (유물)-[:FOUND_IN]->(석탑)이다. 석탑에서 발견된 유물은 (relic)-[:FOUND_IN]->(tower) 방향이다.
- 출토지는 (유물)-[:EXCAVATED_FROM]->(s:Site)이고 r.findspotRaw에 설명문 표기가 있다.
- DURING_REIGN_OF.kind 값은 '건립' · '창건' · '완성' · '창건(설)' · '사건' 다섯 가지다.
  '완성'은 재위기에 완공된 것(예: 경주 황룡사지 9층 목탑), '창건(설)'은 설명문이 '…로 보기도 한다'처럼 설로만 전하는 창건, '사건'은 재위기에 그곳에서 있었던 일이다.
- '○○왕 재위기에 건립 · 창건 · 완성된 유산'은 유산에 바로 붙은 DURING_REIGN_OF만 본다 —
  (h:Heritage)-[r:DURING_REIGN_OF]->(p:Person {name: '○○'}) WHERE r.kind IN ['건립', '창건', '창건(설)', '완성']. kind · year · evidenceid를 함께 돌려준다.
  장소를 거치는 (h)-[:LOCATED_IN|REPRESENTS]->(:Site)-[:DURING_REIGN_OF]->(p)는 쓰지 않는다 — 장소의 DURING_REIGN_OF는 '절의 창건 시기'일 뿐 그 절에 있는 개별 유산(후대 건물 · 불상 · 불화)이 그때 만들어졌다는 뜻이 아니다.
- 왕과 '관련된 유산'처럼 연결 종류를 정하지 않은 질문은 유산이 속하거나 대표하는 장소를 거치는 길 (h)-[:LOCATED_IN|REPRESENTS]->(s:Site)-[:DURING_REIGN_OF]->(p)도 함께 찾고, 어느 길인지와 장소 이름을 결과 열로 돌려준다.
- 유산 자체의 시기는 Heritage.createdIn(원문 시대 칸의 연도 — 대부분 비어 있음), ORIGINATED_IN 관계의 r.source(원문 시대 표기)로도 볼 수 있다.
- 관계 속성 role · kind는 LLM이 쓴 자유 기술이라 값이 제각각이다. 역할로 거를 때는 그 역할이 붙은 관계 하나에만 조건을 걸고(예: 사건 참여 역할이면 PARTICIPATED_IN에만),
  r.role로 본다(예: pr.role CONTAINS '의병'). evidenceid는 청크 id라 역할을 거르는 데 쓰지 않는다. 그 인물과 이어진 유산 쪽 관계에는 역할 조건을 걸지 않는다.
- 유형 분류 4단은 Heritage 속성 g(1단) · b(2단) · m(3단) · s(4단)이고 원문 그대로다(빈칸은 값 없음 = null). 유형 노드와 OF_TYPE 관계는 없다.
  유형은 항상 g · b · m · s 속성으로 거른다. 같은 이름이 여러 단계에 있다(예: '무덤'은 b와 m 모두).
  '아님' 조건은 coalesce(h.s, '') <> '…' 로 쓴다(그냥 <>면 빈칸 유산이 빠짐).
  서로 다른 유산 두 개의 유형을 볼 때는 변수를 나눈다(t.s = '탑', b.b = '불교조각').
- Era는 6개(삼국, 신라, 통일신라, 고려, 조선, 근대)이고 order가 시대 순이다. 시대를 알 수 없는 유산은 ORIGINATED_IN이 없다.
  한 유산이 두 시대에 이어질 수 있으므로 셀 때 count(DISTINCT h)를 쓴다. ORIGINATED_IN의 r.source는 원문 시대 표기, r.isEraInferred는 연대로 추정했으면 true · 원문에 시대가 있으면 false.
- 좌표는 Heritage.lat(위도) · Heritage.lon(경도)이고 없으면 null이다. 거리(미터)는
  point.distance(point({latitude: a.lat, longitude: a.lon}), point({latitude: b.lat, longitude: b.lon})) 로 구한다.
- Organization.name은 원문 표기 그대로라 같은 기관이 여러 이름으로 있다(예: '불국사', '대한불교조계종 불국사', '불국사박물관'). 기관 이름은 CONTAINS로 찾는다.
  소유는 OWNED_BY, 관리는 MANAGED_BY다. '소유하거나 관리하는'이면 [:OWNED_BY|MANAGED_BY]를 쓴다.
"""


def value_notes() -> str:
    """보충 설명 끝에 붙일 값 목록 — 스키마의 '값 예'는 3개뿐이라 전체 값을 그래프에서 읽어 알려 준다"""
    des = q("MATCH (d:Designation:MP)<-[:DESIGNATED_AS]-(h) RETURN d.name AS v, count(h) AS n ORDER BY n DESC")
    eras = q("MATCH (e:Era:MP) RETURN e.name AS v ORDER BY e.order")
    lines = ["- Designation.name 전체: " + ", ".join(f"{r.v}({r.n})" for r in des.itertuples()),
             "- Era.name 전체(시대 순): " + ", ".join(eras["v"])]
    for prop, lv in (("g", 1), ("b", 2), ("m", 3)):
        vals = q(f"MATCH (h:Heritage:MP) WHERE h.{prop} IS NOT NULL RETURN h.{prop} AS v, count(*) AS n ORDER BY n DESC")
        lines.append(f"- 유형 {lv}단 h.{prop} 전체: " + ", ".join(f"{r.v}({r.n})" for r in vals.itertuples()))
    return "\n".join(lines)


# 공통 질문 · 우리 역량 질문과 다른 질문으로 3개까지 — (질문, Cypher)
EXAMPLES = [
    ("병자호란에 참여한 인물을 인물별로 나누고, 각 인물과 이어진 유산과 그 관계를 알려줘.",
     """MATCH (p:Person)-[pr:PARTICIPATED_IN]->(e:Event {name: '병자호란'}) MATCH (h:Heritage)-[r]->(p) RETURN p.name AS 인물, pr.role AS 참여역할, h.name AS 유산, type(r) AS 유산과의관계, r.evidenceid AS 근거청크 ORDER BY 인물 LIMIT 50"""),
    ("분황사에 속한 유산과 각 유산의 관리기관은?",
     """MATCH (h:Heritage)-[:LOCATED_IN]->(s:Site {name: '분황사'}) OPTIONAL MATCH (h)-[:MANAGED_BY]->(o:Organization) RETURN s.name AS 장소, h.name AS 유산, collect(DISTINCT o.name) AS 관리기관 LIMIT 50"""),
    ("진흥왕과 이어진 유산을 직접 연결과 장소를 거친 연결로 나눠 알려줘.",
     """MATCH (p:Person {name: '진흥왕'}) MATCH (h:Heritage) WHERE EXISTS { (h)-->(p) } OR EXISTS { (h)-[:LOCATED_IN|REPRESENTS]->(:Site)-[:DURING_REIGN_OF]->(p) } OPTIONAL MATCH (h)-[r]->(p) OPTIONAL MATCH (h)-[:LOCATED_IN|REPRESENTS]->(s:Site)-[r2:DURING_REIGN_OF]->(p) RETURN h.name AS 유산, collect(DISTINCT type(r) + coalesce('(' + r.kind + ')', '')) AS 직접관계, collect(DISTINCT r.evidenceid) AS 직접근거청크, collect(DISTINCT s.name) AS 경유장소, collect(DISTINCT r2.evidenceid) AS 장소근거청크, h.createdIn AS 유산연도, head([(h)-[o:ORIGINATED_IN]->() | o.source]) AS 원문시대 LIMIT 50"""),
]


# 🔒 5-4. Text2Cypher — 스키마는 그래프에서 읽고, 검사(EXPLAIN) → 반려되면 오류를 붙여 다시(최대 3번) → 읽기 전용 실행
T2C_SYSTEM = """아래 스키마의 Neo4j 그래프에 대한 질문을 Cypher 한 문장으로 옮깁니다.
- 스키마에 있는 라벨 · 관계 · 프로퍼티만 씁니다. 모든 노드에 MP 라벨이 함께 붙어 있습니다
- 관계는 [스키마]의 '관계' 목록에 적힌 (시작 라벨)-[관계]->(끝 라벨) 조합에만 있습니다. 목록에 없는 라벨 사이에 그 관계를 쓰지 않습니다(예: 유산에 붙은 관계를 다른 노드에서 찾지 않습니다)
- 읽기 전용(MATCH … RETURN)만 씁니다. 결과 열에는 한국어 별칭을 붙이고 LIMIT 50 이하로 제한합니다
- 이름이 정확하지 않을 수 있으면 CONTAINS를 씁니다
- 설명 없이 Cypher만 답합니다

[스키마]
{schema}

[보충 설명]
{notes}

[예문]
{examples}"""
t2c_chain = ChatPromptTemplate.from_messages([("system", T2C_SYSTEM), ("human", "{request}")]) | llm | StrOutputParser()
WRITE_WORDS = re.compile(r"\b(CREATE|MERGE|SET|DELETE|DETACH|REMOVE|DROP|LOAD|CALL|FOREACH)\b", re.IGNORECASE)
MAX_TRIES = 3

def text2cypher(question: str, schema: str) -> dict:
    examples = "\n\n".join(f"질문: {a}\nCypher: {b}" for a, b in EXAMPLES) or "(없음)"
    request, cypher, error = question, "", ""
    attempts = []   # 보고서용 기록만 — 흐름은 스타터와 같다
    for attempt in range(1, MAX_TRIES + 1):
        cypher = t2c_chain.invoke({"schema": schema, "notes": NOTES,
                                   "examples": examples, "request": request}).strip()
        cypher = re.sub(r"^```(?:cypher)?|```$", "", cypher, flags=re.MULTILINE).strip().rstrip(";").strip()
        if WRITE_WORDS.search(cypher):
            error = "읽기 전용이 아닙니다"
        else:
            try:
                with driver.session(default_access_mode=READ_ACCESS) as session:
                    session.run("EXPLAIN " + cypher).consume()
                    rows = session.execute_read(lambda tx: [r.data() for r in tx.run(cypher)])
                attempts.append({"try": attempt, "cypher": cypher, "error": ""})
                return {"cypher": cypher, "rows": rows[:50], "tries": attempt, "error": "", "attempts": attempts}
            except Exception as e:
                error = str(e).splitlines()[0][:300]
        attempts.append({"try": attempt, "cypher": cypher, "error": error})
        request = f"{question}\n\n[반려된 쿼리]\n{cypher}\n[오류]\n{error}"
    return {"cypher": cypher, "rows": [], "tries": MAX_TRIES, "error": error, "attempts": attempts}


# 🔒 5-5. 답 생성 — 모든 조 같은 지시문. 근거가 없으면 '모른다'
ANSWER_SYSTEM = """당신은 경주 문화유산 질문에 답하는 도우미입니다. 아래 [자료]만 근거로 한국어로 답합니다.
- [그래프 질의 결과]는 그래프에서 정확히 센 · 찾은 결과입니다. 숫자와 목록은 여기 있으면 이것을 따릅니다
- [그래프 질의 결과]는 함께 적힌 Cypher가 질문의 조건(종목 · 분류 · 시대 · 거리 · 기관 등)을 이미 걸러 낸 결과입니다. 결과 행에 그 조건 칸이 보이지 않아도 조건을 만족한 것으로 보고 답합니다
- 결과가 종목별 · 시대별 건수 표이면 합계도 더해서 답합니다
- 그래프 질의 결과가 비어 있거나 오류일 때만 [관련 문단]과 [그래프 이웃]으로 답을 찾습니다
- [관련 문단]과 [그래프 이웃]은 설명을 보태는 데 씁니다
- 목록을 답할 때는 유산 명칭을 빠짐없이 적습니다
- 자료로 답할 수 없으면 "자료로는 알 수 없습니다"라고 답하고, 지어내지 않습니다"""
answer_chain = ChatPromptTemplate.from_messages(
    [("system", ANSWER_SYSTEM), ("human", "[질문]\n{question}\n\n[자료]\n{context}")]) | llm | StrOutputParser()

def build_context(t2c: dict, seeds: list[dict], expanded: pd.DataFrame) -> str:
    lines = ["[그래프 질의 결과]", f"실행한 Cypher: {t2c['cypher'] or '(없음)'}"]
    if t2c["error"]:
        lines.append(f"(오류로 결과 없음: {t2c['error'][:120]})")
    if t2c["rows"]:
        lines += [json.dumps(r, ensure_ascii=False, default=str) for r in t2c["rows"]]
    else:
        lines.append("(없음)")
    lines.append("\n[관련 문단]")
    lines += [f"- ({s['name']}) {s['text']}" for s in seeds]
    lines.append("\n[그래프 이웃]")
    if len(expanded):
        lines += [json.dumps(r, ensure_ascii=False, default=str) for r in expanded.to_dict("records")]
    else:
        lines.append("(없음)")
    return "\n".join(lines)

def ask(question: str) -> dict:
    t0 = time.time()
    t2c = text2cypher(question, SCHEMA)
    seeds = vector_search(question)
    expanded = graph_expand([s["heritage_id"] for s in seeds])
    context = build_context(t2c, seeds, expanded)
    answer = answer_chain.invoke({"question": question, "context": context})
    # 스타터 결과 칸(answer · cypher · cypher_rows · cypher_error · tries · chunks) + 보고서용 기록
    return {"question": question, "answer": answer, "cypher": t2c["cypher"], "cypher_rows": len(t2c["rows"]),
            "cypher_error": t2c["error"], "tries": t2c["tries"], "chunks": [s["chunk_id"] for s in seeds],
            "rows": t2c["rows"], "attempts": t2c["attempts"],
            "seeds": [{k: s.get(k) for k in ("chunk_id", "heritage_id", "name", "score", "text")} for s in seeds],
            "expanded": expanded.to_dict("records") if len(expanded) else [],
            "context": context, "seconds": round(time.time() - t0, 1)}


def run_batch(items: list[dict], tag: str) -> Path:
    results = []
    for it in items:
        print(f"… {it['id']} {it['question']}")
        r = ask(it["question"])
        results.append({"id": it["id"], "qtype": it.get("qtype", ""), "expect": it.get("expect", ""), **r})
        print(f"   → {r['cypher_rows']}행 · 시도 {r['tries']}번 · {r['seconds']}s" + (f" · 오류 {r['cypher_error'][:80]}" if r["cypher_error"] else ""))
    payload = {"tag": tag, "model": "gpt-6-luna (reasoning_effort none, temperature 0)", "neo4j": NEO4J_URI,
               "embedding": "BAAI/bge-m3 normalize_embeddings=True, k=4", "run_at": datetime.now().isoformat(timespec="seconds"),
               "schema": SCHEMA, "stats": graph_stats(), "schema_notes": NOTES, "examples": EXAMPLES,
               "expand_cypher": EXPAND_CYPHER.strip(), "results": results}
    path = OUT / f"{tag}_results.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print("저장 →", path)
    return path


SCHEMA = graph_schema()
NOTES = SCHEMA_NOTES.strip() + "\n" + value_notes()

if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        print(__doc__)
    elif args[0] == "--common":
        run_batch(COMMON, "common")
    elif args[0] == "--file":
        tag = args[args.index("--tag") + 1] if "--tag" in args else "custom"
        run_batch(json.loads(Path(args[1]).read_text(encoding="utf-8")), tag)
    else:
        r = ask(" ".join(args))
        print(f"[답]\n{r['answer']}\n\n[Cypher] ({r['tries']}번째, {r['cypher_rows']}행)"
              f"{' 오류: ' + r['cypher_error'] if r['cypher_error'] else ''}\n{r['cypher']}")
        print("[문단]", ", ".join(r["chunks"]))
    driver.close()
