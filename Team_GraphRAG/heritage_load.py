"""전처리 CSV(out/*.csv) → Neo4j 적재 — 모든 노드에 MP 라벨, 유산 노드의 키는 id(= 원본 id)

실행:  python heritage_load.py [CSV 폴더(기본 out)] [--reset] [--dry-run]
  --dry-run : Neo4j에 접속하지 않고 CSV만 읽어 '적재하면 몇 개가 되어야 하는지'만 출력한다
  --reset   : 우리 조 노드(MP 라벨)와 mp_ 로 시작하는 제약·인덱스만 지우고 처음부터 다시 적재한다(수업 그래프는 그대로)
접속 정보(.env 또는 환경변수):  NEO4J_PASSWORD (필수) · NEO4J_URI(기본 bolt://localhost:7687) · NEO4J_USER(기본 neo4j)

설계 메모
- MERGE라 몇 번 돌려도 같은 그래프가 된다(관계도 MERGE).
- Heritage 키는 id(원본 id, 청크·임베딩의 heritage_id와 같은 값) — 벡터 검색에서 그래프로 건너가는 다리.
  목록 번호 no는 값으로 두고 인덱스를 건다. 다른 노드는 CSV 열 이름 그대로(person_id·person_name …).
- MENTIONS_PERSON은 (유산, 인물, role_est)마다 한 개 — 한 유산에서 한 사람이 역할을 여러 개 가질 수 있다. role(확정)은 사람이 확인한 3건에만 있다.
- REIGN_CONTEXT는 출발이 유산(Heritage)일 수도 절(Site)일 수도 있다 — 같은 이름의 관계를 출발 라벨별로 나눠 적재한다.
- 적재가 끝나면 노드·관계 수를 CSV 줄 수와 대조한다.
"""
import os
import sys
from pathlib import Path

import pandas as pd

# (라벨, CSV 파일, 키 열, 노드 속성 열, 적재 키 이름(없으면 CSV 열 이름과 같음))
NODES = [
    ("Designation", "kinds", "kind_name", ["kind_name"], None),
    ("HeritageType", "types", "type_id", ["type_id", "type_name", "gcode_name"], None),
    ("Organization", "organizations", "org_id", ["org_id", "org_name"], None),
    ("Era", "eras", "era_id", ["era_id", "era_name"], None),
    ("Site", "sites", "site_id", ["site_id", "site_name"], None),
    ("Person", "persons", "person_id", ["person_id", "person_name"], None),
    ("Event", "events", "event_id", ["event_id", "event_name"], None),
]
HERITAGE_PROPS = ["no", "name", "overview", "era_raw", "era_basis", "latitude", "longitude", "bcode_name", "mcode_name"]

CONSTRAINTS = [("Heritage", "id")] + [(label, key) for label, _, key, _, _ in NODES]
INDEXES = [("Heritage", "no"), ("Person", "person_name"), ("Site", "site_name"), ("Organization", "org_name"),
           ("Era", "era_name")]

# 관계: (이름, CSV, 시작 라벨, CSV의 시작 열, 시작 키, 끝 라벨, CSV의 끝 열, 끝 키, 관계 속성 열, MERGE 때 관계를 구분하는 속성, 행 거르기(열, 값))
# 유산 표(heritages)의 칸 하나가 관계 하나가 되는 것은 '열'을 그 칸으로 적는다.
H_ = ("Heritage", "heritage_id", "id")                                   # 시작이 유산인 경우(CSV의 heritage_id → 노드의 id)
RELS = [
    ("HAS_DESIGNATION", "heritages", *H_, "Designation", "kind_name", "kind_name", [], [], None),
    ("OF_TYPE", "heritages", *H_, "HeritageType", "type_id", "type_id", [], [], None),
    ("MANAGED_BY", "heritages", *H_, "Organization", "org_id", "org_id", [], [], None),
    ("FROM_ERA", "heritages", *H_, "Era", "era_id", "era_id", [], [], None),
    ("OWNED_BY", "heritage_owner", *H_, "Organization", "org_id", "org_id", [], [], None),
    ("PART_OF_SITE", "heritage_site", *H_, "Site", "site_id", "site_id", ["rule"], [], None),
    # 인물 — 이미지로 정한 관계 설계
    ("MENTIONS_PERSON", "heritage_person", *H_, "Person", "person_id", "person_id", ["role", "evidence"], ["role_est"], None),
    ("COMMEMORATES", "heritage_commemorates", *H_, "Person", "person_id", "person_id", ["evidence"], [], None),
    ("TOMB_OF", "heritage_tomb_of", *H_, "Person", "person_id", "person_id", [], [], None),
    ("FOUNDED_BY", "heritage_founded_by", *H_, "Person", "person_id", "person_id", ["evidence"], [], None),
    ("COMPLETED_BY", "heritage_completed_by", *H_, "Person", "person_id", "person_id", ["evidence"], [], None),
    ("REIGN_CONTEXT", "reign_context", "Heritage", "source_id", "id", "Person", "person_id", "person_id", ["year", "evidence"], ["kind"], ("source_label", "Heritage")),
    ("REIGN_CONTEXT", "reign_context", "Site", "source_id", "site_id", "Person", "person_id", "person_id", ["year", "evidence"], ["kind"], ("source_label", "Site")),
    ("POSTHUMOUS_CONTEXT", "heritage_posthumous", *H_, "Person", "person_id", "person_id", ["evidence"], ["kind"], None),
    # 사건
    ("PARTICIPATED_IN", "person_event", "Person", "person_id", "person_id", "Event", "event_id", "event_id", ["area", "evidence", "source_id"], ["role"], None),
    ("RELATED_EVENT", "heritage_event", *H_, "Event", "event_id", "event_id", ["evidence"], [], None),
]
HERITAGE_COLUMN = {"HAS_DESIGNATION": "kind_name", "OF_TYPE": "type_id", "MANAGED_BY": "org_id", "FROM_ERA": "era_id"}   # 유산 표의 어느 칸이 관계가 되는가


def read(folder: Path, name: str) -> list[dict]:
    """CSV → 행 목록. 빈 칸은 None, 글자는 고치지 않는다."""
    try:
        df = pd.read_csv(folder / f"{name}.csv", encoding="utf-8-sig", dtype=str, keep_default_na=False, na_values=[""])
    except pd.errors.EmptyDataError:                                   # 줄이 하나도 없는 표
        return []
    df = df.astype(object).where(df.notna(), None)
    return df.to_dict("records")


def convert(rows: list[dict], floats=(), ints=()) -> list[dict]:
    for r in rows:
        for c in floats:
            if r.get(c) is not None:
                r[c] = float(r[c])
        for c in ints:
            if r.get(c) is not None:
                r[c] = int(float(r[c]))
    return rows


def rel_rows(folder: Path, spec: tuple) -> list[dict]:
    """관계 한 종류의 행: {s: 시작 키, e: 끝 키, 속성…} (끝이 비었거나 거르기에 안 맞는 행은 뺀다)"""
    rel, csv_name, _, s_col, _, _, e_col, _, props, ident, flt = spec
    rows = read(folder, csv_name)
    if csv_name == "heritages":
        e_col = HERITAGE_COLUMN[rel]
    out = []
    for r in rows:
        if flt and r.get(flt[0]) != flt[1]:
            continue
        if r.get(e_col) is None or r.get(s_col) is None:
            continue
        out.append({"s": r[s_col], "e": r[e_col], **{c: r.get(c) for c in props + ident}})
    return convert(out, ints=("year",))


def expected_counts(folder: Path) -> dict[str, int]:
    """CSV에서 센, 적재 후 있어야 하는 노드·관계 수"""
    exp: dict[str, int] = {"Heritage": len(read(folder, "heritages"))}
    for label, f, *_ in NODES:
        exp[label] = len(read(folder, f))
    for spec in RELS:
        rows = rel_rows(folder, spec)
        key = f"[{spec[0]}]"
        exp[key] = exp.get(key, 0) + len({(r["s"], r["e"], *[r[i] for i in spec[9]]) for r in rows})
    return exp


def load_env() -> None:
    """현재 폴더(또는 위 폴더)의 .env를 읽어 환경변수에 넣는다. python-dotenv가 있으면 그걸 쓰고, 없으면 KEY=VALUE 줄만 직접 읽는다."""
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


def main(folder: str, reset: bool, dry: bool) -> None:
    f = Path(folder)
    exp = expected_counts(f)
    if dry:
        print("적재하면 있어야 하는 수(CSV 기준)")
        for k, v in exp.items():
            print(f"  {k:<22}{v:>6}")
        return

    try:
        from neo4j import GraphDatabase
    except ImportError:
        sys.exit("neo4j 패키지가 없습니다 → pip install neo4j")
    load_env()
    pw = os.environ.get("NEO4J_PASSWORD")
    if not pw:
        sys.exit("NEO4J_PASSWORD가 없습니다(.env 확인)")
    driver = GraphDatabase.driver(os.environ.get("NEO4J_URI", "bolt://localhost:7687"),
                                  auth=(os.environ.get("NEO4J_USER", "neo4j"), pw))
    driver.verify_connectivity()
    run = lambda cy, **p: driver.execute_query(cy, **p)

    def load(cypher: str, rows: list[dict], batch: int = 500) -> None:
        for i in range(0, len(rows), batch):
            run(cypher, rows=rows[i:i + batch])

    if reset:
        run("MATCH (n:MP) DETACH DELETE n")
        names, _, _ = run("SHOW CONSTRAINTS YIELD name WHERE name STARTS WITH 'mp_' RETURN name")
        for r in names:
            run(f"DROP CONSTRAINT {r['name']} IF EXISTS")
        names, _, _ = run("SHOW INDEXES YIELD name, type WHERE name STARTS WITH 'mp_' AND type <> 'LOOKUP' RETURN name")
        for r in names:
            run(f"DROP INDEX {r['name']} IF EXISTS")
        print("우리 조(MP) 노드와 mp_ 제약·인덱스를 지웠습니다")

    # 1) 제약·인덱스 — 이름은 mp_ 로 시작해야 정리(--reset)에서 함께 지워진다
    for label, key in CONSTRAINTS:
        run(f"CREATE CONSTRAINT mp_{label.lower()}_{key} IF NOT EXISTS FOR (n:{label}) REQUIRE n.{key} IS UNIQUE")
    for label, prop in INDEXES:
        run(f"CREATE INDEX mp_{label.lower()}_{prop} IF NOT EXISTS FOR (n:{label}) ON (n.{prop})")

    # 2) 노드
    heritages = convert(read(f, "heritages"), floats=("latitude", "longitude"))
    for r in heritages:
        r["id"] = r["heritage_id"]
    sets = ", ".join(f"h.{p} = r.{p}" for p in HERITAGE_PROPS)
    load(f"""UNWIND $rows AS r
             MERGE (h:Heritage:MP {{id: r.id}})
             SET {sets}
             FOREACH (_ IN CASE WHEN r.latitude IS NOT NULL AND r.longitude IS NOT NULL THEN [1] ELSE [] END |
                 SET h.location = point({{latitude: r.latitude, longitude: r.longitude}}))""", heritages)
    print(f"Heritage {len(heritages)}")
    for label, fname, key, props, _ in NODES:
        rows = read(f, fname)
        sets = ", ".join(f"n.{p} = r.{p}" for p in props if p != key)
        load(f"UNWIND $rows AS r MERGE (n:{label}:MP {{{key}: r.{key}}})" + (f" SET {sets}" if sets else ""), rows)
        print(f"{label} {len(rows)}")

    # 3) 관계
    for spec in RELS:
        rel, _, s_label, _, s_key, e_label, _, e_key, props, ident, _ = spec
        rows = rel_rows(f, spec)
        ident_map = ", ".join(f"{i}: r.{i}" for i in ident)
        sets = ", ".join(f"x.{p} = r.{p}" for p in props)
        load(f"""UNWIND $rows AS r
                 MATCH (a:{s_label}:MP {{{s_key}: r.s}}), (b:{e_label}:MP {{{e_key}: r.e}})
                 MERGE (a)-[x:{rel}{' {' + ident_map + '}' if ident_map else ''}]->(b)"""
             + (f" SET {sets}" if sets else ""), rows)
        print(f"[{rel}] {s_label}→{e_label} CSV {len(rows)}행")

    # 4) 대조
    print("\n── 점검: 그래프의 수 ↔ CSV에서 센 수")
    ok = True
    got_nodes = {r["l"]: r["n"] for r in run(
        "MATCH (n:MP) UNWIND labels(n) AS l WITH l WHERE l <> 'MP' RETURN l, count(*) AS n")[0]}
    got_rels = {r["t"]: r["n"] for r in run("MATCH (:MP)-[r]->(:MP) RETURN type(r) AS t, count(*) AS n")[0]}
    for k, v in exp.items():
        g = got_rels.get(k.strip("[]"), 0) if k.startswith("[") else got_nodes.get(k, 0)
        mark = "✅" if g == v else "⚠️"
        ok &= g == v
        print(f"  {mark} {k:<22} 그래프 {g:>5} / CSV {v:>5}")
    pts = run("MATCH (h:Heritage:MP) WHERE h.location IS NOT NULL RETURN count(h) AS n")[0][0]["n"]
    nco = sum(1 for r in heritages if r["latitude"] is not None and r["longitude"] is not None)
    print(f"  {'✅' if pts == nco else '⚠️'} Heritage.location(point) 그래프 {pts} / 좌표 있는 유산 {nco}")
    print("모두 일치" if ok and pts == nco else "⚠️ 다른 곳이 있습니다")
    driver.close()


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    main(args[0] if args else str(Path(__file__).parent / "out"), "--reset" in sys.argv, "--dry-run" in sys.argv)
