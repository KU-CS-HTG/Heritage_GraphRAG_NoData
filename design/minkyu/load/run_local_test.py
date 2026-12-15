"""스타터 2·3절과 똑같은 방식(load · make_unique)으로 정형 칸을 적재하고 공통 질문 Cypher를 돌려 기준값과 맞춰 본다.

실행(저장소 루트에서):  python design/minkyu/load/run_local_test.py [--reset] [_data/heritage_raw.json 경로]
  --reset : 적재 전에 MP 노드를 전부 지운다(내 로컬 Neo4j에서만 쓸 것)
  Neo4j  : bolt://localhost:7687, 비밀번호는 .env 의 NEO4J_PASSWORD (스타터와 같음)
  데이터 : 기본 _data/heritage_raw.json (저장소에는 없음 — 각자 로컬에 둔다)
"""
import json, os, sys
from pathlib import Path
import pandas as pd
from dotenv import find_dotenv, load_dotenv
from neo4j import GraphDatabase
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from structured_rows import build_rows, CONSTRAINTS, TYPE_CYPHER, LOAD_CYPHER

load_dotenv(find_dotenv(usecwd=True))
args = [a for a in sys.argv[1:] if not a.startswith("--")]
DATA = Path(args[0]) if args else Path("_data/heritage_raw.json")
if not DATA.exists():
    sys.exit(f"데이터 파일이 없습니다: {DATA.resolve()}  (저장소 루트에서 실행했는지, _data/ 를 두었는지 확인)")
if not os.environ.get("NEO4J_PASSWORD"):
    sys.exit("NEO4J_PASSWORD 가 없습니다. 스타터와 같은 .env 를 저장소 루트에 두세요")
heritage = json.loads(DATA.read_text(encoding="utf-8"))
HERITAGE = {h["id"]: h for h in heritage}
driver = GraphDatabase.driver("bolt://localhost:7687", auth=("neo4j", os.environ["NEO4J_PASSWORD"]))
driver.verify_connectivity()
print("neo4j 연결 완료 · 이미 있는 MP 노드:", driver.execute_query("MATCH (n:MP) RETURN count(n) AS n")[0][0]["n"])

# ── 🔒 도우미 그대로
def q(cypher, **params):
    records, _, _ = driver.execute_query(cypher, **params)
    return pd.DataFrame([r.data() for r in records])
def load(cypher, rows, batch=200):
    for i in range(0, len(rows), batch):
        driver.execute_query(cypher, rows=rows[i:i + batch])
    print(f"적재 {len(rows)}행")
def make_unique(label, prop):
    driver.execute_query(f"CREATE CONSTRAINT mp_{label.lower()}_{prop} IF NOT EXISTS FOR (n:{label}) REQUIRE n.{prop} IS UNIQUE")
    print(f"제약 mp_{label.lower()}_{prop}")

if "--reset" in sys.argv:
    driver.execute_query("MATCH (n:MP) DETACH DELETE n")

# ── 2-1 ~ 2-3
rows, type_rows = build_rows(heritage)
for lb, pr in CONSTRAINTS: make_unique(lb, pr)
load(TYPE_CYPHER, type_rows)
load(LOAD_CYPHER, rows)

# ── 3 🔒 graph_schema / graph_stats 그대로
LABELS = "reduce(s = '', l IN [x IN labels({v}) WHERE x <> 'MP'] | s + ':' + l)"
def graph_schema():
    nodes = q(f"""MATCH (n:MP) WITH {LABELS.format(v="n")} AS label, n UNWIND keys(n) AS k
        RETURN label, k AS prop, count(*) AS n, collect(DISTINCT n[k])[..3] AS examples ORDER BY label, n DESC""")
    rels = q(f"""MATCH (a:MP)-[r]->(b:MP) RETURN {LABELS.format(v="a")} AS src, type(r) AS rel, {LABELS.format(v="b")} AS dst,
               count(*) AS n, collect(DISTINCT keys(r)) AS keysets ORDER BY n DESC""")
    lines = ["노드(라벨 · 프로퍼티 · 값 예)"]
    for label, g in nodes.groupby("label", sort=False):
        props = ", ".join(f"{r.prop} 예: {' | '.join(str(e)[:30] for e in r.examples)}" for r in g.itertuples())
        lines.append(f"- ({label}) {{{props}}}")
    lines.append("관계")
    for r in rels.itertuples():
        props = sorted({k for ks in r.keysets for k in ks})
        extra = f" {{{', '.join(props)}}}" if props else ""
        lines.append(f"- ({r.src})-[:{r.rel}{extra}]->({r.dst})  {r.n}개")
    return "\n".join(lines)
def graph_stats():
    s = {"노드": int(q("MATCH (n:MP) RETURN count(n) AS n").iloc[0, 0]),
         "관계": int(q("MATCH (:MP)-[r]->(:MP) RETURN count(r) AS n").iloc[0, 0])}
    labels = q("MATCH (n:MP) UNWIND labels(n) AS l WITH l WHERE l <> 'MP' RETURN l, count(*) AS n ORDER BY n DESC")
    types = q("MATCH (:MP)-[r]->(:MP) RETURN type(r) AS t, count(*) AS n ORDER BY n DESC")
    s["라벨별"] = dict(zip(labels["l"], labels["n"].astype(int)))
    s["관계 타입별"] = dict(zip(types["t"], types["n"].astype(int)))
    s["유산 노드(id가 꾸러미 id)"] = int(q("MATCH (n:MP) WHERE n.id IN $ids RETURN count(n) AS n", ids=list(HERITAGE)).iloc[0, 0])
    return s

print("\n===== graph_schema() =====\n" + graph_schema())
print("\n===== graph_stats() =====\n" + json.dumps(graph_stats(), ensure_ascii=False, indent=1))

# ── 3-1 공통 질문 Cypher (정형만으로 풀리는 C01·C02·C03·C05 + Q2·Q3)
pd.set_option("display.width", 200); pd.set_option("display.max_colwidth", 60); pd.set_option("display.max_rows", 100)
CQ = {
"C01 불교 유산 종목별": """
MATCH (h:Heritage)-[:OF_TYPE]->(:HeritageType)-[:SUB_TYPE_OF*0..3]->(t:HeritageType)
WHERE t.name IN ['불교','불교조각','불교회화','불교공예']
WITH DISTINCT h MATCH (h)-[:HAS_DESIGNATION]->(d:Designation)
RETURN d.name AS 종목, count(h) AS 건수 ORDER BY 건수 DESC""",
"C01 전체": """
MATCH (h:Heritage)-[:OF_TYPE]->(:HeritageType)-[:SUB_TYPE_OF*0..3]->(t:HeritageType)
WHERE t.name IN ['불교','불교조각','불교회화','불교공예'] RETURN count(DISTINCT h) AS 건수""",
"C02 불국사 소유·관리 국보": """
MATCH (h:Heritage)-[:OWNED_BY|MANAGED_BY]->(o:Organization), (h)-[:HAS_DESIGNATION]->(:Designation {name:'국보'})
WHERE o.name CONTAINS '불국사'
RETURN DISTINCT h.name AS 유산 ORDER BY 유산""",
"C03 첨성대 500m": """
MATCH (c:Heritage {name:'경주 첨성대'}), (h:Heritage)
WHERE h <> c AND h.location IS NOT NULL AND point.distance(c.location, h.location) <= 500
RETURN h.name AS 유산, round(point.distance(c.location, h.location)) AS 거리m ORDER BY 거리m""",
"C05 최다 시대·주된 유형": """
MATCH (h:Heritage)-[:FROM_ERA]->(e:Era)
WITH e, count(h) AS n ORDER BY n DESC LIMIT 1
MATCH (h:Heritage)-[:FROM_ERA]->(e), (h)-[:OF_TYPE]->(t:HeritageType)
RETURN e.name AS 시대, n AS 건수, t.name AS 유형, count(h) AS 유형건수 ORDER BY 유형건수 DESC LIMIT 5""",
"C05 시대별": "MATCH (h:Heritage)-[:FROM_ERA]->(e:Era) RETURN e.name AS 시대, count(h) AS 건수 ORDER BY 건수 DESC",
"Q2 천마총·금관총 출토 박물관 관리": """
MATCH (s:Site)<-[:EXCAVATED_FROM]-(h:Heritage)-[:MANAGED_BY]->(:Organization {name:'국립경주박물관'}),
      (h)-[:OF_TYPE]->(t:HeritageType)
WHERE s.name IN ['천마총','금관총']
RETURN s.name AS 출토지, t.name AS 유형, count(h) AS 건수, collect(h.name) AS 유산 ORDER BY 출토지, 건수 DESC""",
"Q3 통일신라 원문 표기별·종목별": """
MATCH (h:Heritage)-[:HAS_DESIGNATION]->(d:Designation) WHERE h.era_raw CONTAINS '통일신라'
RETURN h.era_raw AS 시대표기, d.name AS 종목, count(h) AS 건수 ORDER BY 건수 DESC""",
"Q3 전체": "MATCH (h:Heritage) WHERE h.era_raw CONTAINS '통일신라' RETURN count(h) AS 전체건수",
"Q4 정형 부분(감은사지 Site)": """
MATCH (h:Heritage)-[:PART_OF_SITE]->(s:Site {name:'감은사지'})-[:PART_OF_SITE*0]-() RETURN h.name AS 유산""",
}
for title, cy in CQ.items():
    print(f"\n===== {title} =====")
    print(q(cy).to_string(index=False))
driver.close()
