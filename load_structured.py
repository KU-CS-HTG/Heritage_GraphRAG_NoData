"""
경주 문화유산 — 정형 칸 적재 (gyeongju_heritage_schema.ttl 기준)

  python load_structured.py           # 적재(MERGE라 여러 번 돌려도 같은 그래프)
  python load_structured.py --reset   # MP 노드를 모두 지우고 처음부터 적재

만드는 것
  노드: Heritage, Designation, Era, Organization   (모두 :MP 라벨 함께)
  관계: DESIGNATED_AS, ORIGINATED_IN, MANAGED_BY, OWNED_BY
  Heritage 속성: name, aliases, createdIn(원문 시대 칸의 연도), chunkId(이 유산 설명문 청크의 chunk_id 목록, heritage_chunks.json), lat, lon
  ORIGINATED_IN 관계 속성: source(원문 시대 칸 표기 그대로), isEraInferred(연대로 추정했으면 true, 원문에 시대가 있으면 false)
  유형 4단은 노드가 아니라 Heritage 속성 g · b · m · s(원문 gcodeName · bcodeName · mcodeName · scodeName 그대로, 빈칸은 null)로 넣는다.
설명문에서 뽑는 Site·Person·Event와 나머지 관계는 extract_text.py가 만든다.
"""
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase

BASE = Path(__file__).parent
load_dotenv(BASE / ".env")
heritage = json.loads((BASE / "_data" / "heritage_raw.json").read_text(encoding="utf-8"))
# 유산 id → 청크 id 목록(순서대로). 설명문이 빈 유산은 청크가 없어 값 없음
CHUNK_IDS = {}
for c in sorted(json.loads((BASE / "_data" / "heritage_chunks.json").read_text(encoding="utf-8")),
                key=lambda c: (c["heritage_id"], c["order"])):
    CHUNK_IDS.setdefault(c["heritage_id"], []).append(c["chunk_id"])

# ---------------------------------------------------------------------
# 시대 정규화 — TTL의 Era 6개: 삼국, 신라, 통일신라, 고려, 조선, 근대
# ---------------------------------------------------------------------
ERAS = ["삼국", "신라", "통일신라", "고려", "조선", "근대"]
ERA_WORD = re.compile(r"통일신라|원삼국|삼국|신라|고려|조선|근대|대한제국|일제")
YEAR = re.compile(r"(?<!\d)(\d{3,4})(?!\d)(?!\s*세기)")
CENTURY = re.compile(r"(\d{1,2})\s*(?:세기|c)\s*(초|전반|중|후반|말)?")


def year_to_era(y: int) -> str:
    if y <= 676:
        return "신라"          # 경주 유산이므로 삼국 통일 전은 신라로 본다
    if y <= 935:
        return "통일신라"
    if y <= 1392:
        return "고려"
    if y <= 1896:
        return "조선"
    return "근대"


def parse_era(raw: str) -> tuple[list[str], str | None, int | None]:
    """ccceName → (시대 목록, 근거 '원문' / '연대 추정', 연도)"""
    raw = (raw or "").strip()
    years = [int(y) for y in YEAR.findall(raw)]
    made_year = years[0] if years else None
    if not raw or raw == "미상":
        return [], None, None

    eras = []
    for w in ERA_WORD.findall(raw):
        e = {"대한제국": "근대", "일제": "근대"}.get(w, w)
        if e == "원삼국":       # 원삼국은 6개 시대 어디에도 넣지 않는다
            continue
        if e not in eras:
            eras.append(e)
    if eras:
        return eras, "원문", made_year

    # 시대 낱말이 없으면 연도 → 세기 순으로 추정
    if made_year:
        return [year_to_era(made_year)], "연대 추정", made_year
    m = CENTURY.search(raw)
    if m:
        c, part = int(m.group(1)), m.group(2)
        y = (c - 1) * 100 + {"초": 10, "전반": 25, "중": 50, "후반": 75, "말": 90}.get(part, 50)
        return [year_to_era(y)], "연대 추정", None
    return [], None, None


def to_float(s):
    try:
        v = float(s)
        return v if v != 0 else None     # 0은 좌표 없음
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------
# 행 만들기
# ---------------------------------------------------------------------
LEVELS = ["gcodeName", "bcodeName", "mcodeName", "scodeName"]
rows, era_report = [], Counter()
for h in heritage:
    eras, basis, made_year = parse_era(h.get("ccceName"))
    era_report[(h.get("ccceName") or "", tuple(eras), basis)] += 1

    rows.append({
        "id": h["id"],
        "name": h["ccbaMnm1"],
        "aliases": [h["ccbaMnm2"]] if h.get("ccbaMnm2") else [],
        "eraRaw": h.get("ccceName") or None,                                     # → ORIGINATED_IN.source
        "eraInferred": {"연대 추정": True, "원문": False}.get(basis),            # → ORIGINATED_IN.isEraInferred
        "createdIn": made_year,
        "lat": to_float(h.get("latitude")),
        "lon": to_float(h.get("longitude")),
        "chunkId": CHUNK_IDS.get(h["id"]),
        "designation": h["ccmaName"],
        # 유형 4단 — 원문 칸 그대로(반복 '무덤>무덤'도 고치지 않음), 빈 글자는 null
        **{prop: h.get(col) or None for prop, col in zip("gbms", LEVELS)},
        "eras": eras,
        "admin": (h.get("ccbaAdmin") or "").strip() or None,
        "owner": (h.get("ccbaPoss") or "").strip() or None,
    })

# ---------------------------------------------------------------------
# Neo4j
# ---------------------------------------------------------------------
NEO4J_URI = os.environ.get("GYEONGJU_NEO4J_URI", "bolt://localhost:7688")   # 프로젝트 전용 컨테이너
driver = GraphDatabase.driver(NEO4J_URI, auth=("neo4j", os.environ["NEO4J_PASSWORD"]))
driver.verify_connectivity()
run = lambda cypher, **p: driver.execute_query(cypher, **p)[0]

if "--reset" in sys.argv:
    run("MATCH (n:MP) DETACH DELETE n")
    print("MP 노드 모두 삭제")

CONSTRAINTS = [("Heritage", "id"), ("Designation", "name"), ("Era", "name"),
               ("Organization", "name")]
run("DROP CONSTRAINT mp_heritagetype_path IF EXISTS")      # 예전 유형 노드용 — 유형은 이제 Heritage 속성
for label, prop in CONSTRAINTS:
    run(f"CREATE CONSTRAINT mp_{label.lower()}_{prop} IF NOT EXISTS "
        f"FOR (n:{label}) REQUIRE n.{prop} IS UNIQUE")

# 시대 6개는 미리 만들어 둔다(순서용 order 포함)
run("""UNWIND range(0, size($eras) - 1) AS i
       MERGE (e:Era:MP {name: $eras[i]}) SET e.order = i + 1""", eras=ERAS)

LOAD = """
UNWIND $rows AS r
MERGE (h:Heritage:MP {id: r.id})
SET h.name = r.name, h.aliases = r.aliases,
    h.createdIn = r.createdIn, h.lat = r.lat, h.lon = r.lon, h.chunkId = r.chunkId,
    h.g = r.g, h.b = r.b, h.m = r.m, h.s = r.s

MERGE (d:Designation:MP {name: r.designation})
MERGE (h)-[:DESIGNATED_AS]->(d)

WITH h, r
CALL (h, r) {
  UNWIND r.eras AS en
  MATCH (e:Era:MP {name: en})
  MERGE (h)-[o:ORIGINATED_IN]->(e)
  SET o.source = r.eraRaw, o.isEraInferred = r.eraInferred
}
CALL (h, r) {
  WITH h, r WHERE r.admin IS NOT NULL
  MERGE (o:Organization:MP {name: r.admin})
  MERGE (h)-[:MANAGED_BY]->(o)
}
CALL (h, r) {
  WITH h, r WHERE r.owner IS NOT NULL
  MERGE (o:Organization:MP {name: r.owner})
  MERGE (h)-[:OWNED_BY]->(o)
}
"""
for i in range(0, len(rows), 100):
    run(LOAD, rows=rows[i:i + 100])
print(f"적재 {len(rows)}행")

# ---------------------------------------------------------------------
# 통계
# ---------------------------------------------------------------------
print("\n[노드]")
for r in run("""MATCH (n:MP) WITH [l IN labels(n) WHERE l <> 'MP'][0] AS l
                RETURN l, count(*) AS c ORDER BY c DESC"""):
    print(f"  {r['l']:<14}{r['c']}")
print("[관계]")
for r in run("MATCH (:MP)-[x]->(:MP) RETURN type(x) AS t, count(*) AS c ORDER BY c DESC"):
    print(f"  {r['t']:<16}{r['c']}")
print("[시대별 유산]")
for r in run("""MATCH (e:Era:MP) OPTIONAL MATCH (h:Heritage)-[:ORIGINATED_IN]->(e)
                RETURN e.name AS era, e.order AS o, count(h) AS c ORDER BY o"""):
    print(f"  {r['era']:<8}{r['c']}")
no_era = run("MATCH (h:Heritage:MP) WHERE NOT (h)-[:ORIGINATED_IN]->() RETURN count(h) AS c")[0]["c"]
print(f"  (시대 없음) {no_era}")

out = BASE / "era_mapping_report.tsv"
out.write_text("ccceName\t시대\t근거\t건수\n" + "\n".join(
    f"{raw}\t{','.join(e)}\t{b or ''}\t{c}" for (raw, e, b), c in sorted(era_report.items(), key=lambda x: -x[1])),
    encoding="utf-8")
print(f"\n시대 대응 결과 → {out.name}")
driver.close()
