"""팀원이 내보낸 그래프 파일(결과/1조_graph.json, 노트북 6-2b가 만든 것)로 Neo4j에 그 그래프를 그대로 복원한다.

왜 쓰나: 같은 그래프를 보려고 적재 파일(extracted_raw · name_maps · reigns)과 코드를 맞추지 않아도,
          팀원이 저장한 1조_graph.json 하나로 노드 · 관계 · 속성을 똑같이 만든다. 내 기존 결과와 섞이지 않게 빈(또는 별도) DB에 넣는 것을 권한다.

실행:
    python restore_graph.py 결과/1조_graph.json --uri bolt://localhost:7691 --reset
    python restore_graph.py 결과/1조_graph.json --dry-run          # 접속 없이 읽기만, 몇 개가 만들어질지 출력

접속 비밀번호: 환경변수 NEO4J_PASSWORD(또는 .env). 사용자는 --user(기본 neo4j).
--reset: 이 DB의 MP 노드와 mp_ 로 시작하는 제약을 지우고 시작한다(수업 그래프는 건드리지 않는다).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

BATCH = 500


def load_env() -> None:
    try:
        from dotenv import find_dotenv, load_dotenv
        load_dotenv(find_dotenv(usecwd=True))
        return
    except ImportError:
        pass
    for d in [Path.cwd(), *Path.cwd().parents]:
        env = d / ".env"
        if env.is_file():
            for line in env.read_text(encoding="utf-8-sig").splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
            return


def decode(v):
    """내보낸 값을 되돌린다. 좌표(Point)·날짜는 이 프로젝트 그래프에 없으므로 만나면 경고만 한다."""
    if isinstance(v, dict) and any(k.startswith("$") for k in v):
        raise ValueError(f"지원하지 않는 값 종류: {list(v)}")
    if isinstance(v, list):
        return [decode(x) for x in v]
    return v


def plan(graph: dict) -> tuple[dict, dict, list]:
    nodes_by_labels: dict[tuple, list] = defaultdict(list)
    for n in graph["nodes"]:
        nodes_by_labels[tuple(n["labels"])].append({"k": n["k"], "props": {p: decode(v) for p, v in n["props"].items()}})
    rels_by_type: dict[str, list] = defaultdict(list)
    for r in graph["rels"]:
        rels_by_type[r["type"]].append({"a": r["a"], "b": r["b"], "props": {p: decode(v) for p, v in r["props"].items()}})
    cons = [c for c in graph.get("constraints", []) if "UNIQ" in str(c.get("type", "")).upper()]
    return nodes_by_labels, rels_by_type, cons


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("graph", type=Path, help="1조_graph.json")
    ap.add_argument("--uri", default=os.environ.get("RESTORE_NEO4J_URI") or os.environ.get("NEO4J_URI", "bolt://localhost:7687"))
    ap.add_argument("--user", default="neo4j")
    ap.add_argument("--reset", action="store_true", help="이 DB의 MP 노드와 mp_ 제약을 먼저 지운다")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    graph = json.loads(args.graph.read_text(encoding="utf-8-sig"))
    nodes_by_labels, rels_by_type, cons = plan(graph)
    n_nodes = sum(len(v) for v in nodes_by_labels.values())
    n_rels = sum(len(v) for v in rels_by_type.values())
    print(f"파일: 팀 {graph.get('team')} · 노드 {n_nodes} · 관계 {n_rels} · 제약 {len(cons)}")
    for labels, rows in sorted(nodes_by_labels.items(), key=lambda x: -len(x[1])):
        print(f"  노드 {':'.join(labels):<26}{len(rows):>5}")
    for t, rows in sorted(rels_by_type.items(), key=lambda x: -len(x[1])):
        print(f"  관계 {t:<26}{len(rows):>5}")
    if args.dry_run:
        print("\n--dry-run: 접속하지 않았습니다")
        return 0
    if "7687" in args.uri:
        print("⚠️ 7687은 수업용 DB입니다. 우리 그래프를 따로 두려면 다른 포트의 전용 컨테이너를 쓰세요(--uri bolt://localhost:7691 등).")
        if input("그래도 이 DB에 복원할까요? (yes 입력) ").strip().lower() != "yes":
            return 1

    try:
        from neo4j import GraphDatabase
    except ImportError:
        sys.exit("neo4j 패키지가 없습니다 → python -m pip install neo4j")
    load_env()
    pw = os.environ.get("NEO4J_PASSWORD")
    if not pw:
        sys.exit("NEO4J_PASSWORD가 없습니다(.env 확인)")
    driver = GraphDatabase.driver(args.uri, auth=(args.user, pw))
    driver.verify_connectivity()
    run = lambda cy, **p: driver.execute_query(cy, **p)
    print(f"\n접속: {args.uri}")

    if args.reset:
        run("MATCH (n:MP) DETACH DELETE n")
        for r in run("SHOW CONSTRAINTS YIELD name WHERE name STARTS WITH 'mp_' RETURN name")[0]:
            run(f"DROP CONSTRAINT {r['name']} IF EXISTS")
        run("DROP INDEX mp_tmp_k IF EXISTS")
        print("MP 노드와 mp_ 제약을 지웠습니다")
    elif run("MATCH (n:MP) RETURN count(n) AS n")[0][0]["n"]:
        sys.exit("이 DB에 이미 MP 노드가 있습니다 → --reset으로 지우고 시작하거나 빈 DB를 쓰세요")

    for c in cons:
        label, prop = c["labelsOrTypes"][0], c["properties"][0]
        run(f"CREATE CONSTRAINT {c['name']} IF NOT EXISTS FOR (n:`{label}`) REQUIRE n.`{prop}` IS UNIQUE")
    run("CREATE INDEX mp_tmp_k IF NOT EXISTS FOR (n:MP) ON (n._k)")
    run("CALL db.awaitIndexes(60)")

    for labels, rows in nodes_by_labels.items():
        lab = ":".join(f"`{l}`" for l in labels)
        for i in range(0, len(rows), BATCH):
            run(f"UNWIND $rows AS r CREATE (n:{lab}) SET n = r.props SET n._k = r.k", rows=rows[i:i + BATCH])
    print("노드 적재 완료")
    for t, rows in rels_by_type.items():
        for i in range(0, len(rows), BATCH):
            run(f"UNWIND $rows AS r MATCH (a:MP {{_k: r.a}}), (b:MP {{_k: r.b}}) CREATE (a)-[x:`{t}`]->(b) SET x = r.props",
                rows=rows[i:i + BATCH])
    print("관계 적재 완료")
    run("MATCH (n:MP) REMOVE n._k")
    run("DROP INDEX mp_tmp_k IF EXISTS")

    # 대조: 파일이 말하는 통계와 같은지
    got_nodes = {r["l"]: r["n"] for r in run("MATCH (n:MP) UNWIND labels(n) AS l WITH l WHERE l <> 'MP' RETURN l, count(*) AS n")[0]}
    got_rels = {r["t"]: r["n"] for r in run("MATCH (:MP)-[r]->(:MP) RETURN type(r) AS t, count(*) AS n")[0]}
    exp = graph.get("stats", {})
    ok = True
    print("\n── 점검: 복원한 그래프 ↔ 파일의 통계")
    for k, v in exp.get("라벨별", {}).items():
        mark = "✅" if got_nodes.get(k) == v else "⚠️"
        ok &= got_nodes.get(k) == v
        print(f"  {mark} {k:<14} 그래프 {got_nodes.get(k, 0):>5} / 파일 {v:>5}")
    for k, v in exp.get("관계 타입별", {}).items():
        mark = "✅" if got_rels.get(k) == v else "⚠️"
        ok &= got_rels.get(k) == v
        print(f"  {mark} {k:<18} 그래프 {got_rels.get(k, 0):>5} / 파일 {v:>5}")
    print("모두 일치" if ok else "⚠️ 다른 곳이 있습니다")
    driver.close()
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
