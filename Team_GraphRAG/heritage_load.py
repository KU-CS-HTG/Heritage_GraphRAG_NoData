"""전처리 CSV(out/*.csv) → Neo4j 적재 — TTL(gyeongju_heritage_schema.ttl) 기준. 모든 노드에 MP 라벨, 유산 노드의 키는 id(= 원본 id)

실행:  python heritage_load.py [CSV 폴더(기본 out)] [--reset] [--dry-run]
  --dry-run : Neo4j에 접속하지 않고 CSV만 읽어 '적재하면 몇 개가 되어야 하는지'만 출력한다
  --reset   : 우리 조 노드(MP 라벨)와 mp_ 로 시작하는 제약·인덱스만 지우고 처음부터 다시 적재한다(수업 그래프는 그대로)
접속 정보(.env 또는 환경변수):  NEO4J_PASSWORD (필수) · NEO4J_URI(기본 bolt://localhost:7687) · NEO4J_USER(기본 neo4j)

설계 메모
- 노드 속성 이름은 TTL 그대로다(name · lat · lon · body · eraRaw · eraBasis · madeYear · path · level · reignStart · reignEnd …).
  TTL에 없는 속성은 Heritage.no(목록 번호) 하나뿐이다 — 사람이 말하는 번호이고 검증·답 표시에 쓴다.
- Heritage 키는 id(원본 id, 청크·임베딩의 heritage_id와 같은 값) — 벡터 검색에서 그래프로 건너가는 다리.
  다른 노드의 키는 name이다(HeritageType만 path). CSV의 *_id 열은 전처리 안에서 표끼리 잇는 용도라 그래프에는 넣지 않는다.
- 관계는 TTL의 19종이다. MENTIONS_PERSON은 TTL에 없다.
- REIGN_CONTEXT는 출발이 유산(Heritage)일 수도 장소(Site)일 수도 있다 — 같은 이름의 관계를 출발 라벨별로 나눠 적재한다.
- MERGE라 몇 번 돌려도 같은 그래프가 된다(관계도 MERGE). 적재가 끝나면 노드·관계 수를 CSV 줄 수와 대조한다.
"""
import os
import sys
from pathlib import Path

import pandas as pd

# (라벨, CSV 파일, CSV에서 표끼리 잇는 열, 그래프의 키 속성, 노드 속성(CSV 열 이름 = TTL 속성 이름))
NODES = [
    ("Designation", "kinds", "name", "name", ["name"]),
    ("HeritageType", "types", "type_id", "path", ["name", "path"]),
    ("Organization", "organizations", "org_id", "name", ["name"]),
    ("Era", "eras", "era_id", "name", ["name"]),
    ("Site", "sites", "site_id", "name", ["name"]),
    ("Person", "persons", "person_id", "name", ["name", "reignStart", "reignEnd"]),
    ("Event", "events", "event_id", "name", ["name"]),
]
HERITAGE_PROPS = ["no", "name", "displayName", "aliases", "eraRaw", "eraBasis", "madeYear", "lat", "lon", "body"]
INT_PROPS = ("reignStart", "reignEnd", "madeYear", "year")
FLOAT_PROPS = ("lat", "lon")

CONSTRAINTS = [("Heritage", "id")] + [(label, key) for label, _, _, key, _ in NODES]
INDEXES = [("Heritage", "no"), ("Heritage", "name")]

# 관계: (이름, CSV, 시작 라벨, CSV의 시작 열, 끝 라벨, CSV의 끝 열, 관계 속성 열, MERGE 때 관계를 구분하는 속성, 행 거르기(열, 값))
# 시작이 Heritage면 열 값이 곧 id다. 그 밖의 라벨은 NODES의 '표끼리 잇는 열' 값을 그래프의 키(name·path)로 바꿔 쓴다.
RELS = [
    ("HAS_DESIGNATION", "heritages", "Heritage", "heritage_id", "Designation", "kind_name", [], [], None),
    ("OF_TYPE", "heritages", "Heritage", "heritage_id", "HeritageType", "type_id", [], [], None),
    ("FROM_ERA", "heritages", "Heritage", "heritage_id", "Era", "era_id", [], [], None),
    ("MANAGED_BY", "heritages", "Heritage", "heritage_id", "Organization", "org_id", [], [], None),
    ("OWNED_BY", "heritage_owner", "Heritage", "heritage_id", "Organization", "org_id", [], [], None),
    # 장소 — 한 (유산, 장소)에는 하나만
    ("REPRESENTS_SITE", "heritage_represents_site", "Heritage", "heritage_id", "Site", "site_id", [], [], None),
    ("PART_OF_SITE", "heritage_site", "Heritage", "heritage_id", "Site", "site_id", [], [], None),
    ("EXCAVATED_FROM", "heritage_excavated", "Heritage", "heritage_id", "Site", "site_id", ["findspotRaw", "part", "evidence"], [], None),
    ("FOUND_IN", "heritage_found_in", "Heritage", "heritage_id", "Heritage", "target_id", ["evidence"], [], None),
    # 인물
    ("COMMEMORATES", "heritage_commemorates", "Heritage", "heritage_id", "Person", "person_id", ["evidence"], [], None),
    ("RELIC_OF", "heritage_relic_of", "Heritage", "heritage_id", "Person", "person_id", ["evidence"], [], None),
    ("RESIDENCE_OF", "heritage_residence_of", "Heritage", "heritage_id", "Person", "person_id", ["evidence"], [], None),
    ("TOMB_OF", "heritage_tomb_of", "Heritage", "heritage_id", "Person", "person_id", [], [], None),
    ("FOUNDED_BY", "heritage_founded_by", "Heritage", "heritage_id", "Person", "person_id", ["evidence"], [], None),
    ("COMPLETED_BY", "heritage_completed_by", "Heritage", "heritage_id", "Person", "person_id", ["evidence"], [], None),
    ("REIGN_CONTEXT", "reign_context", "Heritage", "source_id", "Person", "person_id", ["year", "evidence"], ["kind"], ("source_label", "Heritage")),
    ("REIGN_CONTEXT", "reign_context", "Site", "source_id", "Person", "person_id", ["year", "evidence"], ["kind"], ("source_label", "Site")),
    ("POSTHUMOUS_CONTEXT", "heritage_posthumous", "Heritage", "heritage_id", "Person", "person_id", ["evidence"], ["kind"], None),
    # 사건
    ("PARTICIPATED_IN", "person_event", "Person", "person_id", "Event", "event_id", ["area", "evidence", "source_id"], ["role"], None),
    ("RELATED_EVENT", "heritage_event", "Heritage", "heritage_id", "Event", "event_id", ["evidence"], [], None),
]
NODE_BY_LABEL = {label: (csv_, join, key) for label, csv_, join, key, _ in NODES}


def read(folder: Path, name: str) -> list[dict]:
    """CSV → 행 목록. 빈 칸은 None, 글자는 고치지 않는다."""
    try:
        df = pd.read_csv(folder / f"{name}.csv", encoding="utf-8-sig", dtype=str, keep_default_na=False, na_values=[""])
    except pd.errors.EmptyDataError:                                   # 줄이 하나도 없는 표
        return []
    df = df.astype(object).where(df.notna(), None)
    return df.to_dict("records")


def convert(rows: list[dict]) -> list[dict]:
    """TTL의 숫자 속성은 숫자로, aliases는 '|'로 나눠 목록으로 바꾼다."""
    for r in rows:
        for c in FLOAT_PROPS:
            if r.get(c) is not None:
                r[c] = float(r[c])
        for c in INT_PROPS:
            if r.get(c) is not None:
                r[c] = int(float(r[c]))
        if r.get("aliases") is not None:
            r["aliases"] = [x for x in str(r["aliases"]).split("|") if x]
    return rows


def key_maps(folder: Path) -> dict[str, dict]:
    """라벨별 {표끼리 잇는 열의 값: 그래프의 키(name·path)} — Heritage는 id가 곧 열 값이라 따로 없다."""
    out = {}
    for label, csv_, join, key, _ in NODES:
        out[label] = {r[join]: r[key] for r in read(folder, csv_) if r.get(join) is not None}
    return out


def rel_rows(folder: Path, spec: tuple, maps: dict | None = None) -> list[dict]:
    """관계 한 종류의 행: {s: 시작 키, e: 끝 키, 속성…} (끝이 비었거나 거르기에 안 맞는 행은 뺀다)"""
    rel, csv_name, s_label, s_col, e_label, e_col, props, ident, flt = spec
    maps = maps or key_maps(folder)
    key_of = lambda label, v: v if label == "Heritage" else maps[label].get(v)
    out = []
    for r in read(folder, csv_name):
        if flt and r.get(flt[0]) != flt[1]:
            continue
        if r.get(e_col) is None or r.get(s_col) is None:
            continue
        s_key, e_key = key_of(s_label, r[s_col]), key_of(e_label, r[e_col])
        if s_key is None or e_key is None:
            continue
        out.append({"s": s_key, "e": e_key, **{c: r.get(c) for c in props + ident}})
    return convert(out)


def expected_counts(folder: Path) -> dict[str, int]:
    """CSV에서 센, 적재 후 있어야 하는 노드·관계 수"""
    exp: dict[str, int] = {"Heritage": len(read(folder, "heritages"))}
    for label, f, *_ in NODES:
        exp[label] = len(read(folder, f))
    maps = key_maps(folder)
    for spec in RELS:
        rows = rel_rows(folder, spec, maps)
        key = f"[{spec[0]}]"
        exp[key] = exp.get(key, 0) + len({(r["s"], r["e"], *[r[i] for i in spec[7]]) for r in rows})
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
    heritages = convert(read(f, "heritages"))
    for r in heritages:
        r["id"] = r["heritage_id"]
    sets = ", ".join(f"h.{p} = r.{p}" for p in HERITAGE_PROPS)
    load(f"UNWIND $rows AS r MERGE (h:Heritage:MP {{id: r.id}}) SET {sets}", heritages)
    print(f"Heritage {len(heritages)}")
    for label, fname, _, key, props in NODES:
        rows = convert(read(f, fname))
        sets = ", ".join(f"n.{p} = r.{p}" for p in props if p != key)
        load(f"UNWIND $rows AS r MERGE (n:{label}:MP {{{key}: r.{key}}})" + (f" SET {sets}" if sets else ""), rows)
        print(f"{label} {len(rows)}")

    # 3) 관계
    maps = key_maps(f)
    for spec in RELS:
        rel, _, s_label, _, e_label, _, props, ident, _ = spec
        rows = rel_rows(f, spec, maps)
        s_key = "id" if s_label == "Heritage" else NODE_BY_LABEL[s_label][2]
        e_key = "id" if e_label == "Heritage" else NODE_BY_LABEL[e_label][2]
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
    print("모두 일치" if ok else "⚠️ 다른 곳이 있습니다")
    driver.close()


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    main(args[0] if args else str(Path(__file__).parent / "out"), "--reset" in sys.argv, "--dry-run" in sys.argv)
