"""✏️ 2-1 — 정형 칸을 적재 행으로 바꾼다 (김민규 안). 노트북 2-1 셀에 그대로 붙여 넣을 수 있게 heritage(원본 목록)만 입력으로 받는다.
원본은 고치지 않고 새 목록 rows / type_rows 를 만든다. 추출 관계(인물·사건·PART_OF)는 수요일 4절에서 붙인다.
12/15 오후: 남산 절터 Site · century · 시대 칸 왕 이름(DATED_TO_REIGN) · district 추가 (다른 조 역량 질문 15개로 시험한 뒤 보강, ../설계_수정_후보.md)
"""
import re

# ── 시대 6종 묶음(FROM_ERA). 원문은 era_raw 로 그대로 둔다(Q3). 연대만 있는 것(1509~1614년 등 12건)은 추정하지 않는다 → 관계 없음
def era6(s: str | None) -> str | None:
    s = s or ""
    if "통일신라" in s: return "통일신라"
    if "고려" in s: return "고려"
    if "조선" in s: return "조선"
    if any(k in s for k in ("근대", "일제", "대한제국", "광복")) or re.search(r"19[0-9]{2}", s): return "근대"
    if "신라" in s: return "신라"
    if "삼국" in s: return "삼국"
    return None

# ── 기관 정규화(OWNED_BY·MANAGED_BY 노드 이름). 원문은 관계의 raw 에 남긴다
MASKED = re.compile(r"^.＊＊＊$")
def norm_org(s: str | None) -> str | None:
    s = (s or "").strip()
    if not s: return None
    if MASKED.match(s) or s == "개인": return "개인"                      # 가린 개인 이름은 노드로 만들지 않고 '개인' 하나로
    if s in ("국유", "국가", "국가유산청", "국가유산청 등", "국토해양부 외"): return "국가"
    s = re.sub(r"^대한불교조계종\s*", "", s)                                # 대한불교조계종 불국사 → 불국사
    s = re.sub(r"\s*(등|외)$", "", s)                                     # 경주시 등 → 경주시
    return s

# ── 유적(Site). 고분 3곳은 EXCAVATED_FROM, 사찰(…사/…사지/…암)·남산 절터(남산 ○○곡/○○계/○○사지/○○암)는 PART_OF_SITE — 모두 명칭 앞부분 규칙
TOMBS = ("천마총", "금관총", "황남대총")
TEMPLE_RX = re.compile(r"^(?:경주\s+)?(\S+?(?:사지|사|암))(?:\s|$)")
NOT_TEMPLE = {"덕봉정사", "북산서사", "경주표암"}                             # '사'·'암'으로 끝나지만 절이 아님. '삼안총'은 총포라 TOMBS 에 없음
NAMSAN_RX = re.compile(r"^경주\s*남산\s+")                                 # 경주 남산 용장사곡 삼층석탑 → 남산 용장사곡
VALLEY_RX = re.compile(r"^(\S+?(?:곡|계))(?:\s|$)")
def site_of(name: str) -> tuple[str, str] | None:
    n = re.sub(r"^경주\s+", "", name)
    for t in TOMBS:
        if n.startswith(t): return t, "고분"
    m = NAMSAN_RX.match(name)
    if m:                                                                # 남산은 골짜기(곡·계)나 암자·절터 이름으로 묶는다
        rest = name[m.end():]
        v = TEMPLE_RX.match(rest) or VALLEY_RX.match(rest)
        return (f"남산 {v.group(1)}", "절터") if v else None
    m = TEMPLE_RX.match(name)
    if m and m.group(1) not in NOT_TEMPLE: return m.group(1), "사찰"
    return None

# ── 세기(century). '8세기' 글자 → 그대로, 아니면 괄호 안 연도·'서기 N'·'N년' 에서 계산. 재위 N년(예: 경덕왕 8년)은 괄호 안 서기 연도를 우선해 피한다
def century(s: str | None) -> int | None:
    s = s or ""
    m = re.search(r"(\d{1,2})\s*세기", s)
    if m: return int(m.group(1))
    m = re.search(r"\(\s*(\d{2,4})\s*(?:년)?", s) or re.search(r"서기\s*(\d{2,4})", s) or re.search(r"(?<!\d)(\d{3,4})\s*년", s)
    return (int(m.group(1)) - 1) // 100 + 1 if m else None

# ── 시대 칸의 왕 이름(38건) → Person 노드 + DATED_TO_REIGN. 4절에서 뽑는 인물과 같은 이름 규칙(○○왕·○○여왕)이라 같은 노드로 합쳐진다
KING_RX = re.compile(r"([가-힣]{1,3}(?:여왕|왕))(?![릉])")
def king_of(s: str | None) -> str | None:
    m = KING_RX.search(s or "")
    return m.group(1) if m else None

# ── 소재지에서 읍·면·동 하나(327건). 도로명만 있거나 '경상북도 경주시'뿐인 31건은 비운다
DIST_RX = re.compile(r"([가-힣]{1,5}(?:읍|면|동))(?=[\s,)\d]|$)")
def district_of(addr: str | None) -> str | None:
    ds = [d for d in DIST_RX.findall(addr or "") if d != "경주시" and not d.endswith("운동")]
    return ds[0] if ds else None

# ── 좌표. '0' 은 좌표 없음(63건), 37.5x 는 서울 국립중앙박물관 좌표(3건) → 비운다
def coord(h: dict) -> tuple[float | None, float | None]:
    lat, lon = float(h["latitude"] or 0), float(h["longitude"] or 0)
    ok = lat != 0 and lon != 0 and not (37.5 < lat < 37.6)
    return (lat, lon) if ok else (None, None)

TYPE_COLS = ("gcodeName", "bcodeName", "mcodeName", "scodeName")

def build_rows(heritage: list[dict]) -> tuple[list[dict], list[dict]]:
    rows, types = [], {}
    for h in heritage:
        path = [h[c] for c in TYPE_COLS if h.get(c)]
        for i in range(len(path)):                                       # 유형 계층: 키 = 전체 경로(같은 이름이 다른 단에 있어도 안 섞임)
            key = ">".join(path[:i + 1])
            types[key] = {"key": key, "name": path[i], "level": i + 1, "parent": ">".join(path[:i]) or None}
        lat, lon = coord(h)
        site = site_of(h["ccbaMnm1"])
        rows.append({
            "id": h["id"], "name": h["ccbaMnm1"],
            "designation": h["ccmaName"],
            "type_key": ">".join(path) or None,
            "era_raw": h.get("ccceName") or None, "era": era6(h.get("ccceName")),
            "century": century(h.get("ccceName")), "king": king_of(h.get("ccceName")),
            "district": district_of(h.get("ccbaLcad")),
            "owner": norm_org(h["ccbaPoss"]), "owner_raw": h["ccbaPoss"],
            "manager": norm_org(h["ccbaAdmin"]), "manager_raw": h["ccbaAdmin"],
            "site": site[0] if site else None, "site_kind": site[1] if site else None,
            "lat": lat, "lon": lon,
        })
    return rows, list(types.values())

# ✏️ 2-2 — 고유 제약 (make_unique 가 mp_ 접두어를 붙인다)
CONSTRAINTS = [("Heritage", "id"), ("Designation", "name"), ("HeritageType", "type_key"),
               ("Organization", "name"), ("Era", "name"), ("Site", "name"), ("Person", "name"), ("Event", "name")]

# ✏️ 2-3 — 적재 Cypher 두 개 (MERGE 라 몇 번 돌려도 같다). 먼저 TYPE_CYPHER(type_rows), 다음 LOAD_CYPHER(rows)
TYPE_CYPHER = """
UNWIND $rows AS r
MERGE (t:HeritageType {type_key: r.key})
  SET t:MP, t.name = r.name, t.level = r.level
WITH t, r WHERE r.parent IS NOT NULL
MERGE (p:HeritageType {type_key: r.parent})
  SET p:MP
MERGE (t)-[:SUB_TYPE_OF]->(p)
"""

LOAD_CYPHER = """
UNWIND $rows AS r
MERGE (h:Heritage {id: r.id})
  SET h:MP, h.name = r.name, h.era_raw = r.era_raw, h.century = r.century, h.district = r.district,
      h.location = CASE WHEN r.lat IS NULL THEN null ELSE point({latitude: r.lat, longitude: r.lon}) END
MERGE (d:Designation {name: r.designation})
  SET d:MP
MERGE (h)-[:HAS_DESIGNATION]->(d)
FOREACH (_ IN CASE WHEN r.type_key IS NULL THEN [] ELSE [1] END |
  MERGE (t:HeritageType {type_key: r.type_key}) SET t:MP
  MERGE (h)-[:OF_TYPE]->(t))
FOREACH (_ IN CASE WHEN r.era IS NULL THEN [] ELSE [1] END |
  MERGE (e:Era {name: r.era}) SET e:MP
  MERGE (h)-[:FROM_ERA]->(e))
FOREACH (_ IN CASE WHEN r.owner IS NULL THEN [] ELSE [1] END |
  MERGE (o:Organization {name: r.owner}) SET o:MP
  MERGE (h)-[ow:OWNED_BY]->(o) SET ow.raw = r.owner_raw)
FOREACH (_ IN CASE WHEN r.manager IS NULL THEN [] ELSE [1] END |
  MERGE (m:Organization {name: r.manager}) SET m:MP
  MERGE (h)-[mg:MANAGED_BY]->(m) SET mg.raw = r.manager_raw)
FOREACH (_ IN CASE WHEN r.site_kind = '고분' THEN [1] ELSE [] END |
  MERGE (s:Site {name: r.site}) SET s:MP, s.kind = '고분'
  MERGE (h)-[:EXCAVATED_FROM]->(s))
FOREACH (_ IN CASE WHEN r.site_kind IN ['사찰', '절터'] THEN [1] ELSE [] END |
  MERGE (s:Site {name: r.site}) SET s:MP, s.kind = r.site_kind
  MERGE (h)-[:PART_OF_SITE]->(s))
FOREACH (_ IN CASE WHEN r.king IS NULL THEN [] ELSE [1] END |
  MERGE (p:Person {name: r.king}) SET p:MP, p.kind = '왕'
  MERGE (h)-[:DATED_TO_REIGN]->(p))
"""
