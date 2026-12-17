"""TTL 점검 — gyeongju_heritage_schema.ttl과 전처리 CSV·적재 코드(heritage_load.py)가 맞는지 본다.
실행: python ttl_check.py [전처리 출력 폴더(기본 out)]      필요한 패키지: rdflib, pandas
확인하는 것
  1) 적재하는 노드 속성이 모두 TTL에 있는가(TTL에 없는 것은 목록으로 보여 준다 — 의도한 확장인지 본다)
  2) 적재하는 관계 19종이 TTL의 관계와 이름·출발·도착이 같은가, 빠지거나 더한 관계는 없는가
  3) 관계 속성(evidence · kind · year …)이 TTL이 '쓰는 관계'로 적은 곳에만 붙었는가
  4) 노드 CSV의 열이 TTL 속성 또는 표끼리 잇는 열(*_id)뿐인가
"""
import csv
import re
import sys
from pathlib import Path

from rdflib import BNode, Graph, Namespace, RDF, RDFS, OWL
from rdflib.collection import Collection

import heritage_load as L

HERE = Path(__file__).parent
O = Path(sys.argv[1] if len(sys.argv) > 1 else HERE / "out")
GH = Namespace("https://example.org/gyeongju-heritage#")
g = Graph()
g.parse(HERE / "gyeongju_heritage_schema.ttl", format="turtle")
short = lambda u: str(u).split("#")[-1]

classes = {short(c) for c in g.subjects(RDF.type, OWL.Class) if not isinstance(c, BNode)} - {"MP"}
node_props: dict[str, set] = {c: set() for c in classes}
for p in g.subjects(RDF.type, OWL.DatatypeProperty):
    dom = g.value(p, RDFS.domain)
    for c in (classes if short(dom) == "MP" else [short(dom)]):
        node_props[c].add(short(p))

def labels_of(node) -> set:
    if isinstance(node, BNode):                                    # owl:unionOf (Heritage Site)
        return {short(x) for x in Collection(g, g.value(node, OWL.unionOf))}
    return {short(node)}

rels = {}                                                          # 관계 이름 → (출발 라벨 집합, 도착 라벨 집합)
for p in g.subjects(RDF.type, OWL.ObjectProperty):
    rels[short(p)] = (labels_of(g.value(p, RDFS.domain)), labels_of(g.value(p, RDFS.range)))
rel_props: dict[str, set] = {r: set() for r in rels}               # 관계 속성 → 쓰는 관계는 TTL 주석에서 읽는다
for p in g.subjects(RDF.type, RDF.Property):
    comment = str(g.value(p, RDFS.comment) or "")
    m = re.search(r"쓰는 관계:\s*(.+?)\.?$", comment)
    for r in re.findall(r"[A-Z_]{4,}", m.group(1) if m else ""):
        if r in rel_props:
            rel_props[r].add(short(p))

ok = True
def report(title: str, bad: list) -> None:
    global ok
    ok &= not bad
    print(("✅" if not bad else "⚠️"), title, bad if bad else "")

print(f"TTL: 클래스 {len(classes)}개 · 관계 {len(rels)}종")
print()
# 1) 노드 속성
EXTENSION = {"Heritage": {"no"}}                                    # TTL에 없지만 쓰는 속성 — Heritage.no(목록 번호)
used = {"Heritage": {"id", *L.HERITAGE_PROPS}, **{lb: set(props) for lb, _, _, _, props in L.NODES}}
for lb, props in used.items():
    extra = props - node_props[lb]
    report(f"노드 속성 {lb}: 적재 {sorted(props)}", sorted(extra - EXTENSION.get(lb, set())))
    if extra & EXTENSION.get(lb, set()):
        print(f"    (TTL에 없는 확장 속성: {sorted(extra & EXTENSION.get(lb, set()))})")
report("TTL의 노드 속성 중 적재하지 않는 것", [f"{lb}.{p}" for lb, ps in node_props.items() for p in sorted(ps - used.get(lb, set()))])

# 2) 관계
loaded = {}
for rel, _, s_label, _, e_label, _, props, ident, _ in L.RELS:
    loaded.setdefault(rel, []).append((s_label, e_label, set(props) | set(ident)))
report("TTL에 있는데 적재하지 않는 관계", sorted(set(rels) - set(loaded)))
report("적재하는데 TTL에 없는 관계", sorted(set(loaded) - set(rels)))
bad = []
for rel, items in loaded.items():
    for s_label, e_label, props in items:
        if rel in rels and not (s_label in rels[rel][0] and e_label in rels[rel][1]):
            bad.append(f"{rel} {s_label}→{e_label} (TTL {sorted(rels[rel][0])}→{sorted(rels[rel][1])})")
        extra = props - rel_props.get(rel, set())
        if extra:
            bad.append(f"{rel} 속성 {sorted(extra)} (TTL {sorted(rel_props.get(rel, set()))})")
report("관계의 출발·도착 라벨과 관계 속성", bad)

# 3) CSV 열
bad = []
for label, f, join, key, props in L.NODES:
    cols = next(csv.reader(open(O / f"{f}.csv", encoding="utf-8-sig")))
    extra = [c for c in cols if c not in node_props[label] and c != join]
    if extra: bad.append(f"{label}({f}.csv): {extra}")
cols = next(csv.reader(open(O / "heritages.csv", encoding="utf-8-sig")))
extra = [c for c in cols if c not in node_props["Heritage"] | {"no", "heritage_id", "kind_name", "type_id", "org_id", "era_id"}]
if extra: bad.append(f"Heritage(heritages.csv): {extra}")
report("노드 CSV 열이 TTL 속성 또는 잇는 열뿐인가", bad)
print("\n일치" if ok else "\n⚠️ 다른 곳이 있습니다")
