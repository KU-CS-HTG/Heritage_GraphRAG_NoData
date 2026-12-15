"""4~5단계 — 질문별 Cypher를 Neo4j에서 실행해 기준값과 대조하고, 5단계의 예문·그래프 확장 질의가 도는지 확인한다
  공통 질문 C01~C05(기준값: out/baseline_common.json — heritage_baseline.py가 만든다)
  우리 역량 질문 CQ1~CQ5(기준값: 아래 EXPECT_CQ — README 3장의 값)
실행:  python heritage_verify.py [CSV·기준값 폴더(기본 out)]
접속 정보는 heritage_load.py와 같다(.env의 NEO4J_PASSWORD · NEO4J_URI · NEO4J_USER).
이 질의들이 5단계(Text2Cypher 예문·보충 설명)와 최종 답의 '정답 Cypher'가 된다. 모든 노드는 우리 조 노드만 잡도록 :MP 라벨을 붙인다.
"""
import json
import os
import sys
from pathlib import Path

from heritage_load import load_env

# ── 질의 ────────────────────────────────────────────────────
Q = {}
Q["C01"] = """
MATCH (h:Heritage:MP)-[:HAS_DESIGNATION]->(d:Designation:MP)
WHERE h.bcode_name IN ['불교조각', '불교회화', '불교공예'] OR (h.bcode_name = '종교신앙' AND h.mcode_name = '불교')
RETURN d.kind_name AS 종목, count(h) AS 건수 ORDER BY 건수 DESC"""
Q["C02"] = """
MATCH (h:Heritage:MP)-[:HAS_DESIGNATION]->(:Designation:MP {kind_name: '국보'})
WHERE EXISTS { MATCH (h)-[:OWNED_BY|MANAGED_BY]->(o:Organization:MP) WHERE o.org_name CONTAINS '불국사' }
RETURN h.no AS no, h.name AS 명칭 ORDER BY toInteger(h.no)"""
Q["C03"] = """
MATCH (c:Heritage:MP) WHERE c.name CONTAINS '첨성대' AND c.location IS NOT NULL
MATCH (h:Heritage:MP) WHERE h <> c AND h.location IS NOT NULL AND point.distance(h.location, c.location) <= 500
RETURN h.no AS no, h.name AS 명칭, round(point.distance(h.location, c.location)) AS 거리m ORDER BY 거리m"""
Q["C04"] = """
MATCH (h:Heritage:MP)-[:MENTIONS_PERSON]->(:Person:MP {person_name: '김유신'}), (h)-[:HAS_DESIGNATION]->(d:Designation:MP)
RETURN DISTINCT h.no AS no, h.name AS 명칭, d.kind_name AS 종목 ORDER BY toInteger(h.no)"""
Q["C05"] = """
MATCH (h:Heritage:MP)-[:FROM_ERA]->(e:Era:MP)
WITH e, count(h) AS n ORDER BY n DESC LIMIT 1
MATCH (h:Heritage:MP)-[:FROM_ERA]->(e), (h)-[:OF_TYPE]->(t:HeritageType:MP)
RETURN e.era_name AS 시대, n AS 시대_유산수, t.type_name AS 유형, count(h) AS 건수 ORDER BY 건수 DESC"""
Q["CQ1"] = """
MATCH (h:Heritage:MP)-[:RELATED_EVENT {role_est: '의병'}]->(e:Event:MP)
WHERE e.event_name IN ['임진왜란', '정유재란']
OPTIONAL MATCH (h)-[:MENTIONS_PERSON {role_est: '의병'}]->(p:Person:MP)
RETURN h.no AS no, h.name AS 명칭, collect(DISTINCT e.event_name) AS 사건, collect(DISTINCT p.person_name) AS 인물
ORDER BY toInteger(h.no)"""
Q["CQ2"] = """
MATCH (s:Site:MP)<-[:PART_OF_SITE]-(h:Heritage:MP)-[:MANAGED_BY]->(:Organization:MP {org_name: '국립경주박물관'}),
      (h)-[:OF_TYPE]->(t:HeritageType:MP {gcode_name: '유물'})
WHERE s.site_name IN ['천마총', '금관총']
RETURN s.site_name AS 출토지, t.type_name AS 유형, count(h) AS 건수 ORDER BY 출토지, 건수 DESC"""
Q["CQ3"] = """
MATCH (h:Heritage:MP)-[:FROM_ERA]->(:Era:MP {era_name: '통일신라시대'}), (h)-[:HAS_DESIGNATION]->(d:Designation:MP)
RETURN d.kind_name AS 종목, count(h) AS 건수 ORDER BY 건수 DESC"""
Q["CQ3-원문"] = """
MATCH (h:Heritage:MP {era_basis: '원문'})-[:FROM_ERA]->(:Era:MP {era_name: '통일신라시대'}), (h)-[:HAS_DESIGNATION]->(d:Designation:MP)
RETURN d.kind_name AS 종목, count(h) AS 건수 ORDER BY 건수 DESC"""
Q["CQ4"] = """
MATCH (h:Heritage:MP)-[:MENTIONS_PERSON {role_est: '건립·창건'}]->(:Person:MP {person_name: '문무왕'}),
      (h)-[:MENTIONS_PERSON {role_est: '완성'}]->(:Person:MP {person_name: '신문왕'}),
      (h)-[:PART_OF_SITE]->(site:Site:MP)
MATCH (tower:Heritage:MP)-[:PART_OF_SITE]->(site) WHERE tower.name CONTAINS '석탑'
MATCH (relic:Heritage:MP)-[:MENTIONS_HERITAGE]->(tower), (relic)-[:OF_TYPE]->(:HeritageType:MP {gcode_name: '유물'}),
      (relic)-[:MANAGED_BY]->(o:Organization:MP)
RETURN DISTINCT site.site_name AS 사찰, tower.name AS 석탑, relic.no AS 유물no, relic.name AS 유물, o.org_name AS 관리기관"""
Q["CQ5"] = """
MATCH (h:Heritage:MP)-[m:MENTIONS_PERSON]->(:Person:MP {person_name: '선덕여왕'})
RETURN h.no AS no, h.name AS 명칭, collect(DISTINCT m.role_est) AS 역할 ORDER BY toInteger(h.no)"""

# README 3장의 기준값 (우리 역량 질문)
EXPECT_CQ = {
    "CQ1": {"4836", "7738", "7743", "7755", "10727", "13819", "13939", "14045"},
    "CQ2": {("천마총", "장신구"): 7, ("천마총", "동물화"): 1, ("천마총", "석공예"): 1, ("천마총", "청동용구"): 1, ("금관총", "장신구"): 2},
    "CQ3": {"보물": 43, "사적": 34, "국보": 18, "시도유형문화유산": 5, "문화유산자료": 2},
    "CQ3-원문": {"보물": 42, "사적": 32, "국보": 18, "시도유형문화유산": 5, "문화유산자료": 2},
    "CQ4": ("감은사", "473", "국립경주박물관"),
    "CQ5": (20, {"건립·창건": 11, "능묘": 3, "유언": 2, "언급": 2, "사건": 2, "기록·문화": 1}),   # (유산 수, 역할별 관계 수 — 한 유산이 역할을 둘 가질 수 있어 합은 21)
}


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

    for key in ["C01", "C02", "C03", "C04", "C05", "CQ1", "CQ2", "CQ3", "CQ3-원문", "CQ4", "CQ5"]:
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
            ref = base.get("C05", {}).get("연대 추정 포함(현재 그래프)", {})
            era = rows[0]["시대"] if rows else None
            got = {r["유형"]: r["건수"] for r in rows}
            check(key, (era == ref.get("top_era") and got == ref.get("types")) if ref else None,
                  f"최다 시대 {era}({rows[0]['시대_유산수'] if rows else 0}건) · 유형별 상위 {dict(list(got.items())[:5])}")
        elif key == "CQ1":
            got = {str(r["no"]) for r in rows}
            check(key, got == EXPECT_CQ[key], f"{len(got)}건 {sorted(got, key=int)}")
        elif key == "CQ2":
            got = {(r["출토지"], r["유형"]): r["건수"] for r in rows}
            check(key, got == EXPECT_CQ[key], f"{got}")
        elif key in ("CQ3", "CQ3-원문"):
            got = {r["종목"]: r["건수"] for r in rows}
            check(key, got == EXPECT_CQ[key], f"합계 {sum(got.values())}건 {got}")
        elif key == "CQ4":
            hit = [(r["사찰"], r["유물no"], r["관리기관"]) for r in rows]
            exp = EXPECT_CQ[key]
            check(key, any(h == exp for h in hit), f"{[(r['사찰'], r['석탑'], r['유물no'], r['유물'], r['관리기관']) for r in rows]}")
        elif key == "CQ5":
            from collections import Counter
            roles = Counter(role for r in rows for role in r["역할"])
            n, exp_roles = EXPECT_CQ[key]
            multi = [(r["no"], r["역할"]) for r in rows if len(r["역할"]) > 1]
            check(key, len(rows) == n and dict(roles) == exp_roles, f"유산 {len(rows)}건 · 역할별 {dict(roles)} · 역할이 둘 이상인 유산 {multi}")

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
