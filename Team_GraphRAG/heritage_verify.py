"""4~5단계 — 질문별 Cypher를 Neo4j에서 실행해 기준값과 대조하고, 5단계의 예문·그래프 확장 질의가 도는지 확인한다
  공통 질문 C01~C05(기준값: out/baseline_common.json — heritage_baseline.py가 만든다)
  우리 역량 질문 CQ1~CQ5 = Q01~Q05(기준값: 같은 파일의 "CQ" 항목)
실행:  python heritage_verify.py [CSV·기준값 폴더(기본 out)]
접속 정보는 heritage_load.py와 같다(.env의 NEO4J_PASSWORD · NEO4J_URI · NEO4J_USER).
이 질의들이 5단계(Text2Cypher 예문·보충 설명)와 최종 답의 '정답 Cypher'가 된다. 모든 노드는 우리 조 노드만 잡도록 :MP 라벨을 붙인다.
"""
import json
import os
import sys
from pathlib import Path

from heritage_load import load_env

# ── 질의 ────────────────────────────────────────────────────  (TTL 이름: name · g · b · m · s · lat · lon · body · eraRaw · eraBasis · madeYear)
Q = {}
Q["C01"] = """
MATCH (h:Heritage:MP)-[:HAS_DESIGNATION]->(d:Designation:MP)
WHERE h.m = '불교' OR h.b IN ['불교조각', '불교회화', '불교공예']
RETURN d.name AS 종목, count(DISTINCT h) AS 건수 ORDER BY 건수 DESC"""
Q["C02"] = """
MATCH (h:Heritage:MP)-[:HAS_DESIGNATION]->(:Designation:MP {name: '국보'})
WHERE EXISTS { MATCH (h)-[:OWNED_BY|MANAGED_BY]->(o:Organization:MP) WHERE o.name CONTAINS '불국사' }
RETURN h.no AS no, h.name AS 명칭 ORDER BY toInteger(h.no)"""
Q["C03"] = """
MATCH (c:Heritage:MP) WHERE c.name CONTAINS '첨성대' AND c.lat IS NOT NULL
MATCH (h:Heritage:MP) WHERE h <> c AND h.lat IS NOT NULL
  AND point.distance(point({latitude: h.lat, longitude: h.lon}), point({latitude: c.lat, longitude: c.lon})) <= 500
RETURN h.no AS no, h.name AS 명칭, round(point.distance(point({latitude: h.lat, longitude: h.lon}), point({latitude: c.lat, longitude: c.lon}))) AS 거리m ORDER BY 거리m"""
Q["C04"] = """
MATCH (p:Person:MP {name: '김유신'}), (h:Heritage:MP)
WHERE EXISTS { (h)-[:TOMB_OF|COMMEMORATES|RELIC_OF|RESIDENCE_OF|FOUNDED_BY|COMPLETED_BY|POSTHUMOUS_CONTEXT|REIGN_CONTEXT]->(p) }
   OR h.body CONTAINS '김유신' OR h.name CONTAINS '김유신'
MATCH (h)-[:HAS_DESIGNATION]->(d:Designation:MP)
RETURN DISTINCT h.no AS no, h.name AS 명칭, d.name AS 종목 ORDER BY toInteger(h.no)"""
Q["C05"] = """
MATCH (h:Heritage:MP)-[:FROM_ERA]->(e:Era:MP)
WITH e, count(h) AS n ORDER BY n DESC LIMIT 1
MATCH (h:Heritage:MP)-[:FROM_ERA]->(e)
RETURN e.name AS 시대, n AS 시대_유산수, h.g AS 유형, count(h) AS 건수 ORDER BY 건수 DESC"""
# ── 우리 역량 질문 Q01~Q05 — 기준값은 baseline_common.json의 "CQ" (heritage_baseline.py가 CSV로 센 값)
Q["CQ1"] = """
MATCH (p:Person:MP)-[:PARTICIPATED_IN {role: '의병'}]->(e:Event:MP)
WHERE e.name IN ['임진왜란', '정유재란']
MATCH (h:Heritage:MP)-[:COMMEMORATES|RELIC_OF|RESIDENCE_OF|FOUNDED_BY]->(p)
MATCH (h)-[:HAS_DESIGNATION]->(d:Designation:MP)
RETURN DISTINCT p.name AS 인물, h.no AS no, h.name AS 유산, d.name AS 종목 ORDER BY 인물, toInteger(h.no)"""
Q["CQ2"] = """
MATCH (s:Site:MP)<-[:EXCAVATED_FROM]-(h:Heritage:MP),
      (h)-[:HAS_DESIGNATION]->(d:Designation:MP), (h)-[:MANAGED_BY]->(o:Organization:MP)
WHERE s.name IN ['천마총', '금관총', '미추왕릉 지구'] AND h.g = '유물'
RETURN s.name AS 출토지, h.no AS no, h.name AS 유물, d.name AS 종목, o.name AS 관리기관
ORDER BY 출토지, toInteger(h.no)"""
Q["CQ3"] = """
MATCH (h:Heritage:MP)-[:FROM_ERA]->(:Era:MP {name: '통일신라'}),
      (h)-[:HAS_DESIGNATION]->(d:Designation:MP), (h)-[:MANAGED_BY]->(o:Organization:MP)
WHERE h.g = '유물'
RETURN o.name AS 관리기관, d.name AS 종목, count(DISTINCT h) AS 건수 ORDER BY 관리기관, 종목"""
Q["CQ3-명칭"] = """
MATCH (h:Heritage:MP)-[:FROM_ERA]->(:Era:MP {name: '통일신라'}),
      (h)-[:HAS_DESIGNATION]->(d:Designation:MP), (h)-[:MANAGED_BY]->(o:Organization:MP)
WHERE h.g = '유물' AND o.name <> '경주시'
RETURN h.no AS no, h.name AS 유물, o.name AS 관리기관, d.name AS 종목 ORDER BY toInteger(h.no)"""
Q["CQ4"] = """
MATCH (h:Heritage:MP)-[:FOUNDED_BY]->(:Person:MP {name: '문무왕'}),
      (h)-[:COMPLETED_BY]->(:Person:MP {name: '신문왕'}),
      (h)-[:REPRESENTS_SITE]->(site:Site:MP)
MATCH (tower:Heritage:MP)-[:PART_OF_SITE]->(site), (tower)-[:MANAGED_BY]->(tower_org:Organization:MP)
WHERE tower.name CONTAINS '석탑' AND tower.g = '유적건조물'
MATCH (relic:Heritage:MP)-[:FOUND_IN]->(tower), (relic)-[:MANAGED_BY]->(relic_org:Organization:MP)
RETURN DISTINCT site.name AS 사찰, tower.name AS 석탑, tower_org.name AS 석탑관리기관, relic.no AS 유물no, relic.name AS 유물, relic_org.name AS 유물관리기관"""
Q["CQ5"] = """
MATCH (h:Heritage:MP)-[r:REIGN_CONTEXT]->(:Person:MP {name: '선덕여왕'})
WHERE r.kind IN ['건립', '창건', '완성']
OPTIONAL MATCH (h)-[:FROM_ERA]->(e:Era:MP)
RETURN h.no AS no, h.name AS 유산, r.kind AS kind, r.year AS 연도, e.name AS 시대 ORDER BY toInteger(h.no)"""
Q["CQ5-절"] = """
MATCH (s:Site:MP)-[r:REIGN_CONTEXT]->(:Person:MP {name: '선덕여왕'})
WHERE r.kind IN ['건립', '창건', '완성']
RETURN s.name AS 절, r.kind AS kind, r.year AS 연도 ORDER BY 절"""


def main(folder: str) -> None:
    from neo4j import GraphDatabase
    load_env()
    driver = GraphDatabase.driver(os.environ.get("NEO4J_URI", "bolt://localhost:7687"),
                                  auth=(os.environ.get("NEO4J_USER", "neo4j"), os.environ["NEO4J_PASSWORD"]))
    driver.verify_connectivity()

    def run(key: str) -> list[dict]:
        records, _, _ = driver.execute_query(Q[key])
        return [r.data() for r in records]

    base_path = Path(folder) / "baseline_common.json"
    base = json.loads(base_path.read_text(encoding="utf-8")) if base_path.exists() else {}
    if not base:
        print(f"⚠️ {base_path} 가 없어 공통 질문(C01~C05)은 결과만 보여 줍니다 → python heritage_baseline.py {folder} _data/heritage_raw.json")

    results, summary = {}, []

    def check(key: str, ok: bool | None, detail: str) -> None:
        mark = "—" if ok is None else ("✅" if ok else "⚠️")
        summary.append((key, mark))
        print(f"{mark} {key}  {detail}")

    cqb = base.get("CQ", {})
    for key in ["C01", "C02", "C03", "C04", "C05", "CQ1", "CQ2", "CQ3", "CQ3-명칭", "CQ4", "CQ5", "CQ5-절"]:
        try:
            rows = results[key] = run(key)
        except Exception as e:                                  # 질의 문법 오류 등
            check(key, False, f"질의 실패: {str(e).splitlines()[0][:200]}")
            continue
        if key == "C01":
            got, exp = {r["종목"]: r["건수"] for r in rows}, base.get("C01_taxonomy", {})
            check(key, got == exp.get("by_kind") if exp else None, f"합계 {sum(got.values())}건 · 종목별 {got}  (기준 {exp.get('count')}건 {exp.get('by_kind')})")
        elif key in ("C02", "C03", "C04"):
            got, exp = {str(r["no"]) for r in rows}, {str(x[0]) for x in base.get(key, {}).get("heritages", [])}
            check(key, got == exp if exp else None, f"{len(got)}건 (기준 {len(exp)}건)" + ("" if got == exp or not exp else f" · 차이 질의에만 {sorted(got - exp)} 기준에만 {sorted(exp - got)}"))
        elif key == "C05":
            ref = base.get("C05", {}).get("연도 환산 포함(현재 그래프)", {})
            era = rows[0]["시대"] if rows else None
            got = {r["유형"]: r["건수"] for r in rows}
            check(key, (era == ref.get("top_era") and got == ref.get("types")) if ref else None,
                  f"최다 시대 {era}({rows[0]['시대_유산수'] if rows else 0}건) · 유형별 상위 {dict(list(got.items())[:5])}")
        elif key == "CQ1":
            exp = {(p, str(no)) for p, hs in cqb.get("Q01", {}).get("by_person", {}).items() for no in hs}
            got = {(r["인물"], str(r["no"])) for r in rows}
            people = sorted({r["인물"] for r in rows})
            check(key, got == exp if exp else None, f"인물 {len(people)}명 {people} · (인물, 유산) {len(got)}쌍 · 유산 {len({n for _, n in got})}건 (기준 {len(exp)}쌍)")
        elif key == "CQ2":
            exp = {(s_, str(x[0]), x[2], x[3]) for s_, xs in cqb.get("Q02", {}).items() for x in xs}
            got = {(r["출토지"], str(r["no"]), r["종목"], r["관리기관"]) for r in rows}
            per = {s_: sum(1 for g in got if g[0] == s_) for s_ in ("천마총", "금관총", "미추왕릉 지구")}
            check(key, got == exp if exp else None, f"출토지별 {per} (기준 { {s_: len(xs) for s_, xs in cqb.get('Q02', {}).items()} })")
        elif key == "CQ3":
            exp = {(o, k): n for o, ks in cqb.get("Q03", {}).get("by_org_kind", {}).items() for k, n in ks.items()}
            got = {(r["관리기관"], r["종목"]): r["건수"] for r in rows}
            check(key, got == exp if exp else None, f"합계 {sum(got.values())}건 (기준 {cqb.get('Q03', {}).get('total')}건) · 관리기관별 {sorted({o for o, _ in got})}")
        elif key == "CQ3-명칭":
            exp = {str(x[0]) for x in cqb.get("Q03", {}).get("non_city", [])}
            got = {str(r["no"]) for r in rows}
            check(key, got == exp if exp else None, f"경주시가 아닌 기관 관리 유물 {len(got)}건 (기준 {len(exp)}건)" + ("" if got == exp or not exp else f" · 차이 질의에만 {sorted(got - exp)} 기준에만 {sorted(exp - got)}"))
        elif key == "CQ4":
            exp = {tuple(map(str, x)) for x in cqb.get("Q04", [])}
            got = {(r["사찰"], r["석탑"], r["석탑관리기관"], str(r["유물no"]), r["유물"], r["유물관리기관"]) for r in rows}
            check(key, got == exp if exp else None, f"{sorted(got)}")
        elif key == "CQ5":
            exp = {str(x[0]) for x in cqb.get("Q05", {}).get("heritages", [])}
            got = {str(r["no"]) for r in rows}
            check(key, got == exp if exp else None, f"재위기 건립·창건·완성 유산 {len(got)}건 (기준 {len(exp)}건): " + ", ".join(f"{r['no']} {r['유산']}({r['kind']}{'·' + str(r['연도']) if r['연도'] else ''})" for r in rows))
        elif key == "CQ5-절":
            exp = {x[0] for x in cqb.get("Q05", {}).get("sites", [])}
            got = {r["절"] for r in rows}
            check(key, got == exp if exp else None, f"재위기에 창건된 절(Site) {sorted(got)} (기준 {sorted(exp)})")

    # ── 적재 후 확인 — 통합 스키마 작업 지침 5장(유형 g·b·m·s · 장소 규칙). 기준 숫자는 우리 그래프 값이다(대표 관계 22건)
    print("\n── 적재 후 확인 (g·b·m·s · 장소 규칙)")
    one = lambda cy: driver.execute_query(cy)[0][0]["n"]
    names = lambda cy: sorted(r["n"] for r in driver.execute_query(cy)[0])
    REL3 = "['REPRESENTS_SITE','PART_OF_SITE','EXCAVATED_FROM']"
    post = [
        ("무덤 b='무덤' 44", "MATCH (h:Heritage:MP) WHERE h.b = '무덤' RETURN count(h) AS n", one, 44),
        ("왕릉 m='왕실무덤' 31", "MATCH (h:Heritage:MP) WHERE h.m = '왕실무덤' RETURN count(h) AS n", one, 31),
        ("일반 무덤 13", "MATCH (h:Heritage:MP) WHERE h.b = '무덤' AND h.m <> '왕실무덤' RETURN count(h) AS n", one, 13),
        ("빈 문자열 h.s='' 0", "MATCH (h:Heritage:MP) WHERE h.s = '' OR h.g = '' OR h.b = '' OR h.m = '' RETURN count(h) AS n", one, 0),
        ("탑·불상을 한 변수에 걸면 0", "MATCH (h:Heritage:MP) WHERE h.s = '탑' AND h.s = '불상' RETURN count(h) AS n", one, 0),
        ("같은 유산·같은 장소에 관계 두 종류 0", f"MATCH (h:Heritage:MP)-[r]->(x:Site:MP) WHERE type(r) IN {REL3} WITH h, x, collect(type(r)) AS ts WHERE size(ts) > 1 RETURN count(*) AS n", one, 0),
        ("FOUND_IN 유물이 장소에도 소속 0", f"MATCH (r:Heritage:MP)-[:FOUND_IN]->(:Heritage:MP) MATCH (r)-[x]->(:Site:MP) WHERE type(x) IN {REL3} RETURN count(*) AS n", one, 0),
        ("양동마을·동궁과 월지 노드 각각 하나", "MATCH (s:Site:MP) WHERE s.name IN ['양동마을','동궁과 월지'] RETURN count(s) AS n", one, 2),
        ("월성·반월성·안압지 Site 중복 없음(0 또는 1)", "MATCH (s:Site:MP) WHERE s.name IN ['월성','반월성','안압지','월지'] RETURN count(s) AS n", lambda cy: one(cy) <= 1, True),
        ("REPRESENTS_SITE 22", "MATCH (:Heritage:MP)-[r:REPRESENTS_SITE]->(:Site:MP) RETURN count(r) AS n", one, 22),
        ("basis 없는 PART_OF_SITE 0", "MATCH (:Heritage:MP)-[r:PART_OF_SITE]->(:Site:MP) WHERE r.basis IS NULL RETURN count(r) AS n", one, 0),
        ("탑과 불상이 함께 있는 절", f"""MATCH (s:Site:MP)<-[:PART_OF_SITE|REPRESENTS_SITE]-(t:Heritage:MP {{s: '탑'}}), (s)<-[:PART_OF_SITE|REPRESENTS_SITE]-(b:Heritage:MP)
WHERE b.b = '불교조각' AND coalesce(b.s, '') IN ['불상', '보살상', ''] RETURN DISTINCT s.name AS n""", names, ['감산사', '기림사', '분황사', '불국사']),
    ]
    for label, cy, fn, want in post:
        try:
            got = fn(cy)
            check(f"확인:{label}", got == want, f"결과 {got} (기대 {want})")
        except Exception as e:
            check(f"확인:{label}", False, f"질의 실패: {str(e).splitlines()[0][:200]}")

    # ── 5단계: Text2Cypher 예문과 그래프 확장 질의가 실제로 도는지 (heritage_graphrag_config.py)
    print("\n── 5단계 확인 — 예문 Cypher와 그래프 확장")
    try:
        from heritage_graphrag_config import EXAMPLES, EXPAND_CYPHER
    except ImportError as e:
        print(f"⚠️ heritage_graphrag_config.py를 읽지 못했습니다: {e}")
        EXAMPLES, EXPAND_CYPHER = [], ""
    for i, (question, cypher) in enumerate(EXAMPLES, 1):
        try:
            records, _, _ = driver.execute_query(cypher)
            rows = [r.data() for r in records]
            results[f"예문{i}"] = rows
            check(f"예문{i}", len(rows) > 0, f"「{question}」 → {len(rows)}행 · 첫 행 {rows[0] if rows else '(없음)'}")
        except Exception as e:
            check(f"예문{i}", False, f"「{question}」 질의 실패: {str(e).splitlines()[0][:200]}")
    if EXPAND_CYPHER:
        try:
            ids = [r["id"] for r in driver.execute_query("MATCH (h:Heritage:MP) WHERE h.no IN ['3239', '4836'] RETURN h.id AS id")[0]]
            records, _, _ = driver.execute_query(EXPAND_CYPHER, ids=ids)
            rows = [r.data() for r in records]
            results["확장"] = rows
            ok = len(rows) == len(ids) and all(set(r) == {"id", "heritage", "links"} and r["links"] for r in rows)
            check("그래프 확장", ok, f"{len(rows)}건 · " + " / ".join(f"{r['heritage']}: {r['links'][:4]}" for r in rows))
        except Exception as e:
            check("그래프 확장", False, f"질의 실패: {str(e).splitlines()[0][:200]}")

    out = Path(folder) / "verify_result.json"
    out.write_text(json.dumps({"summary": summary, "results": results}, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"\n요약: " + " · ".join(f"{k} {m}" for k, m in summary) + f"\n저장 → {out}")
    driver.close()


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(Path(__file__).parent / "out"))
