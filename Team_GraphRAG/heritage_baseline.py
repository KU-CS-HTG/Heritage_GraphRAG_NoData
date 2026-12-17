"""공통 질문 C01~C05의 기준값(정답 후보)을 전처리 CSV(out/*.csv)로 센다 — Neo4j 결과와 맞춰 볼 기준.
실행: python heritage_baseline.py [전처리 출력 폴더(기본 out)] [원본 heritage_raw.json(선택)]
      (먼저 heritage_preprocess.py를 돌려 CSV를 만든다. 원본 경로를 주면 C01의 원본 분류 조합도 출력한다)
결과는 화면에 출력하고 <폴더>/baseline_common.json 에도 저장한다(공통 질문 C01~C05와 우리 역량 질문 CQ=Q01~Q05).
'[확인]'으로 시작하는 줄은 정답이 아니라 기준값이 틀렸을 가능성을 점검하는 보조 출력이다.
⚠ 아래 BUDDHIST_RX(불교 유형 판정)와 거리 기준은 사람이 확인해야 하는 가정이다. 출력의 '불교로 본 유형'과 '제외한 유형'을 꼭 읽어 본다.
"""
import json
import math
import re
import sys
from pathlib import Path

import pandas as pd

# C01 — 유형 이름에 이 낱말이 있으면 불교 관련으로 본다(사찰 건축·불상·불화·불교 공예). 출력된 목록을 보고 고친다.
BUDDHIST_RX = re.compile(r"불교|불상|불화|불탑|사찰|사원|탑|석등|승탑|부도|당간|범종|사리|경전|불전|목판|불")
EXCLUDE_RX = re.compile(r"^$")          # 위 낱말이 들어 있어도 불교가 아닌 유형이 보이면 여기에 적는다
NAME_B_RX = re.compile(r"[가-힣]{2,}사(?:지)?(?:\s|$)|불|탑|석등|당간|범종|석굴|사리|암자")   # [확인] 제외 유형 속 불교 이름 찾기용
RAW_B_RX = re.compile(r"불교|불상|불화|불탑|사찰|사원|불전|범종|사리|석등|승탑|부도|당간|종교")  # [확인] 원본 분류 값에서 불교 관련 찾기용
C02_ORG = "불국사"
C03_CENTER = "첨성대"
C03_RADIUS_M = 500


def haversine_m(lat1, lon1, lat2, lon2) -> float:
    r = 6371008.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


# TTL 기준 CSV의 열 이름(name · lat · lon · body · eraRaw · eraBasis)을 이 파일의 계산식이 쓰는 이름으로 바꿔 읽는다
_RENAME = {"kinds": {"name": "kind_name"}, "types": {"name": "type_name"}, "organizations": {"name": "org_name"}, "eras": {"name": "era_name"},
           "sites": {"name": "site_name"}, "persons": {"name": "person_name"}, "events": {"name": "event_name"},
           "heritages": {"lat": "latitude", "lon": "longitude", "eraRaw": "era_raw", "eraBasis": "era_basis", "body": "overview"}}


def rd(folder: Path, name: str) -> pd.DataFrame:
    df = pd.read_csv(folder / f"{name}.csv", encoding="utf-8-sig", dtype={"heritage_id": str, "no": str})
    df = df.rename(columns=_RENAME.get(name, {}))
    if name == "types":                                   # path(1~4단)에서 원본 분류 단을 되살린다: 1단 gcode · 2단 bcode · 3단 mcode
        seg = df["path"].str.split(">", expand=True).reindex(columns=range(4))
        df["gcode_name"], df["bcode_name"], df["mcode_name"] = seg[0], seg[1], seg[2]
    return df


def cq_baseline(f: Path, H: pd.DataFrame, T: pd.DataFrame, O: pd.DataFrame, E: pd.DataFrame, P: pd.DataFrame) -> dict:
    """우리 역량 질문 Q01~Q05(heritage_graphrag_config.OUR_CQ)의 기준값 — heritage_verify.py가 이 값과 대조한다."""
    cq: dict = {}
    hh = (H if "gcode_name" in H.columns else H.merge(T[["type_id", "gcode_name"]], on="type_id", how="left")).set_index("heritage_id")
    hh["org"] = hh.org_id.map(O.set_index("org_id").org_name)
    hh["era"] = hh.era_id.map(E.set_index("era_id").era_name)
    pname = P.set_index("person_id").person_name
    pid = {v: k for k, v in pname.items()}
    ename = rd(f, "events").set_index("event_id").event_name
    S, HS = rd(f, "sites").set_index("site_id").site_name, rd(f, "heritage_site")
    nsort = lambda c: c.astype(int)
    print("\n══ 우리 역량 질문 기준값")

    # Q01 의병(임진·정유)으로 참여한 인물(PARTICIPATED_IN) → 그 인물을 기리거나(COMMEMORATES)·유품(RELIC_OF)·살았던 집(RESIDENCE_OF)·세운(FOUNDED_BY) 유산과 종목
    pi = rd(f, "person_event")
    ui = pi[(pi.role == "의병") & pi.event_id.map(ename).isin(["임진왜란", "정유재란"])]
    people = set(ui.person_id)
    parts = [rd(f, t_)[["heritage_id", "person_id"]].assign(via=v) for t_, v in
             (("heritage_commemorates", "COMMEMORATES"), ("heritage_relic_of", "RELIC_OF"), ("heritage_residence_of", "RESIDENCE_OF"), ("heritage_founded_by", "FOUNDED_BY"))]
    links = pd.concat(parts)
    links = links[links.person_id.isin(people)]
    q1: dict = {}
    for r in links.itertuples():
        q1.setdefault(pname[r.person_id], {})[hh.loc[r.heritage_id, "no"]] = [hh.loc[r.heritage_id, "name"], hh.loc[r.heritage_id, "kind_name"], r.via]
    print(f"Q01 의병 참여 인물 {len(people)}명 · PARTICIPATED_IN {len(ui)}줄 · 관련 유산 {links.heritage_id.nunique()}건 · (인물, 유산) {sum(len(v) for v in q1.values())}쌍")
    for person, hs in sorted(q1.items()):
        print(f"  {person}: " + ", ".join(f"{no} {v[0]}[{v[1]}·{v[2]}]" for no, v in sorted(hs.items(), key=lambda x: int(x[0]))))
    cq["Q01"] = {"people": sorted(pname[x] for x in people), "participated": len(ui), "by_person": q1,
                 "heritage_count": int(links.heritage_id.nunique()), "pairs": sum(len(v) for v in q1.values())}

    # Q02 천마총·금관총·미추왕릉 지구에서 출토된 유물(EXCAVATED_FROM) — 출토지별 종목·관리기관
    q2 = {}
    EX = rd(f, "heritage_excavated")
    for site in ("천마총", "금관총", "미추왕릉 지구"):
        ids = EX[EX.site_id.map(S) == site].heritage_id
        x = hh.loc[ids][hh.loc[ids].gcode_name == "유물"]
        q2[site] = [[r.no, r.name, r.kind_name, r.org] for r in x.sort_values("no", key=nsort).itertuples()]
        print(f"Q02 {site} 출토 유물 {len(x)}건 · 종목 {x.kind_name.value_counts().to_dict()} · 관리기관 {x.org.value_counts().to_dict()}")
    cq["Q02"] = q2

    # Q03 통일신라 유물 — 관리기관별 종목별 건수, 합계, 경주시가 아닌 기관이 관리하는 유물 명칭
    x = hh[(hh.era == "통일신라") & (hh.gcode_name == "유물")]
    ct = {o: g.kind_name.value_counts().to_dict() for o, g in x.groupby("org")}
    other = [[r.no, r.name, r.org, r.kind_name] for r in x[x.org != "경주시"].sort_values("no", key=nsort).itertuples()]
    print(f"Q03 통일신라 유물 {len(x)}건 · 관리기관별 {ct} · 경주시 아닌 기관 {len(other)}건")
    cq["Q03"] = {"total": len(x), "by_org_kind": ct, "non_city": other}

    # Q04 FOUNDED_BY(문무왕) ∩ COMPLETED_BY(신문왕) → 사찰(REPRESENTS_SITE) → 같은 사찰의 석탑(PART_OF_SITE) → 그 석탑에서 발견된 유물(FOUND_IN) → 각 관리기관
    fb, cb = rd(f, "heritage_founded_by"), rd(f, "heritage_completed_by")
    start = set(fb[fb.person_id == pid["문무왕"]].heritage_id)
    done = set(cb[cb.person_id == pid["신문왕"]].heritage_id)
    RS, FI = rd(f, "heritage_represents_site"), rd(f, "heritage_found_in")
    q4 = []
    for sid in RS[RS.heritage_id.isin(start & done)].site_id.unique():
        members = HS[HS.site_id == sid].heritage_id
        towers = [t for t in members if "석탑" in hh.loc[t, "name"] and hh.loc[t, "gcode_name"] == "유적건조물"]
        for t in towers:
            for r_ in FI[FI.target_id == t].heritage_id:
                q4.append([S[sid], hh.loc[t, "name"], hh.loc[t, "org"], hh.loc[r_, "no"], hh.loc[r_, "name"], hh.loc[r_, "org"]])
    print(f"Q04 {q4}")
    cq["Q04"] = q4

    # Q05 선덕여왕 재위기(REIGN_CONTEXT)에 건립·창건·완성된 유산 — Heritage 출발 줄과 Site 출발 줄
    rc = rd(f, "reign_context")
    sd = rc[(rc.person_id == pid["선덕여왕"]) & rc.kind.isin(["건립", "창건", "완성"])]
    hr = sd[sd.source_label == "Heritage"]
    q5 = sorted(([hh.loc[r.source_id, "no"], hh.loc[r.source_id, "name"], r.kind, "" if pd.isna(r.year) else str(int(float(r.year))),
                  "" if pd.isna(hh.loc[r.source_id, "era"]) else hh.loc[r.source_id, "era"]] for r in hr.itertuples()), key=lambda x: int(x[0]))
    q5_site = sorted([[S[r.source_id], r.kind, "" if pd.isna(r.year) else str(int(float(r.year)))] for r in sd[sd.source_label == "Site"].itertuples()])
    events = int(((rc.person_id == pid["선덕여왕"]) & (rc.kind == "사건")).sum())
    print(f"Q05 선덕여왕 재위기 건립·창건·완성 유산 {len({x[0] for x in q5})}건(행 {len(q5)}) · 절(Site) {[x[0] for x in q5_site]} · (참고) 사건 {events}건")
    cq["Q05"] = {"heritages": q5, "sites": q5_site, "events": events}
    return cq


def main(folder: str, raw_path: str | None = None) -> None:
    f = Path(folder)
    H, T, O, E = rd(f, "heritages"), rd(f, "types"), rd(f, "organizations"), rd(f, "eras")
    P, HO = rd(f, "persons"), rd(f, "heritage_owner")
    out: dict = {}
    H = H.merge(T[["type_id", "type_name", "gcode_name", "bcode_name", "mcode_name"]], on="type_id", how="left")
    brief = lambda d: d[["no", "name"]].astype({"no": str}).values.tolist()

    # ── C01 불교 관련 유산 건수와 종목별 개수
    is_b = H.type_name.fillna("").str.contains(BUDDHIST_RX) & ~H.type_name.fillna("").str.contains(EXCLUDE_RX)
    b = H[is_b]
    # 원본 분류 기준(권장): 종교신앙>불교(사찰 건축) + 불교조각(불상) + 불교회화(불화) + 불교공예
    taxo = H.bcode_name.isin(["불교조각", "불교회화", "불교공예"]) | ((H.bcode_name == "종교신앙") & (H.mcode_name == "불교"))
    tb = H[taxo]
    print("── C01 불교 관련 유산 — 원본 분류 기준(2단·3단)")
    print(f"  → {len(tb)}건 · 종목별 {tb.kind_name.value_counts().to_dict()}")
    print(f"  분류 조합: {tb.groupby(['bcode_name', 'mcode_name'], dropna=False).size().to_dict()}")
    only_name = H[H.type_name.fillna("").str.contains(BUDDHIST_RX) & ~H.type_name.fillna("").str.contains(EXCLUDE_RX)]
    print(f"  유형 이름 낱말 기준 {len(only_name)}건과의 차이: 분류에만 있음 {len(set(tb.heritage_id) - set(only_name.heritage_id))}건 · 낱말에만 있음 {len(set(only_name.heritage_id) - set(tb.heritage_id))}건")
    for r in H[H.heritage_id.isin(set(only_name.heritage_id) - set(tb.heritage_id))].itertuples():
        print(f"    낱말에만: {r.no} {r.name} ({r.gcode_name} > {r.bcode_name} > {r.mcode_name} > {r.type_name})")
    out["C01_taxonomy"] = {"count": len(tb), "by_kind": tb.kind_name.value_counts().to_dict(), "heritages": brief(tb)}
    print("\n── C01 (참고) 유형 이름 낱말 기준 — 위 분류 기준과 비교용")
    print("  불교로 본 유형:", b.type_name.value_counts().to_dict())
    print("  제외한 유형:  ", H[~is_b].type_name.value_counts().to_dict())
    print(f"  → {len(b)}건 · 종목별 {b.kind_name.value_counts().to_dict()}")
    out["C01"] = {"count": len(b), "by_kind": b.kind_name.value_counts().to_dict(),
                  "types_used": b.type_name.value_counts().to_dict()}
    miss = H[~is_b & H.name.fillna("").str.contains(NAME_B_RX)]
    print(f"  [확인] 제외한 유형인데 이름에 불교 낱말이 있는 유산 {len(miss)}건 (불교인데 빠졌을 후보)")
    for t, g in miss.groupby("type_name"):
        print(f"    · {t} ({len(g)}건): " + ", ".join(f"{r.no} {r.name}" for r in g.head(15).itertuples()) + (" …" if len(g) > 15 else ""))
    out["C01"]["maybe_missed"] = [[r.no, r.name, r.type_name] for r in miss.itertuples()]
    if raw_path:
        raw = json.loads(Path(raw_path).read_text(encoding="utf-8"))
        cols = ["gcodeName", "bcodeName", "mcodeName", "scodeName"]
        from collections import Counter
        combos = Counter(tuple((r.get(c) or "").strip() for c in cols) for r in raw)
        hit = {k: n for k, n in combos.items() if any(RAW_B_RX.search(v) for v in k)}
        print(f"  [확인] 원본 분류 조합(1~4단) 중 불교 관련 낱말이 든 것 {len(hit)}종 · 합계 {sum(hit.values())}건")
        for k, n in sorted(hit.items(), key=lambda x: -x[1]):
            print(f"    · {' > '.join(v or '-' for v in k)}  {n}건")
        print("  [확인] 원본 분류 3단(mcodeName) 전체:", dict(Counter((r.get('mcodeName') or '').strip() for r in raw).most_common()))
        out["C01"]["raw_buddhist_combos"] = {" > ".join(k): n for k, n in hit.items()}
    else:
        print("  [확인] 원본 분류 조합은 원본 JSON 경로를 두 번째 인자로 주면 출력한다")

    # ── C02 불국사가 소유하거나 관리하는 국보
    org_ids = set(O[O.org_name == C02_ORG].org_id)
    near = O[O.org_name.str.contains(C02_ORG, na=False) & (O.org_name != C02_ORG)].org_name.tolist()
    owned = set(HO[HO.org_id.isin(org_ids)].heritage_id)
    managed = set(H[H.org_id.isin(org_ids)].heritage_id)
    sel = H[H.heritage_id.isin(owned | managed) & (H.kind_name == "국보")]
    print(f"\n── C02 {C02_ORG}가 소유하거나 관리하는 국보 (비슷한 기관 이름: {near or '없음'})")
    print(f"  소유 {len(owned)}건 · 관리 {len(managed)}건 · 합집합 중 국보 {len(sel)}건")
    for r in sel.itertuples():
        print(f"  - {r.no} {r.name}  (소유 {'O' if r.heritage_id in owned else '-'} / 관리 {'O' if r.heritage_id in managed else '-'})")
    out["C02"] = {"count": len(sel), "heritages": brief(sel), "owned": len(owned), "managed": len(managed)}
    like = O[O.org_name.str.contains(C02_ORG, na=False)]
    l_ids = set(like.org_id)
    l_sel = H[(H.heritage_id.isin(set(HO[HO.org_id.isin(l_ids)].heritage_id)) | H.org_id.isin(l_ids)) & (H.kind_name == "국보")]
    print(f"  [확인] 이름에 '{C02_ORG}'가 들어간 기관 전체 {like.org_name.tolist()} 로 넓히면 국보 {len(l_sel)}건")
    for r in l_sel.itertuples():
        mark = "" if r.heritage_id in set(sel.heritage_id) else "  ← 정확히 일치한 경우에는 빠짐"
        who = O.set_index("org_id").org_name
        own = [who[o] for o in HO[HO.heritage_id == r.heritage_id].org_id]
        print(f"    - {r.no} {r.name}  소유 {own} / 관리 {who[r.org_id]}{mark}")
    out["C02"]["contains_count"] = len(l_sel)
    out["C02"]["contains_heritages"] = brief(l_sel)

    # ── C03 첨성대에서 직선거리 500m 이내
    ctr = H[H.name.str.contains(C03_CENTER, na=False)]
    print(f"\n── C03 {C03_CENTER}에서 직선 {C03_RADIUS_M}m 이내")
    if len(ctr) != 1 or pd.isna(ctr.iloc[0].latitude):
        print("  ⚠ 기준 유산을 하나로 정하지 못함:", ctr[["no", "name", "latitude", "longitude"]].values.tolist())
        out["C03"] = {"error": "기준 유산 불명확"}
    else:
        c = ctr.iloc[0]
        has = H[H.latitude.notna() & H.longitude.notna() & (H.heritage_id != c.heritage_id)].copy()
        has["m"] = [haversine_m(c.latitude, c.longitude, a, b_) for a, b_ in zip(has.latitude, has.longitude)]
        res = has[has.m <= C03_RADIUS_M].sort_values("m")
        print(f"  기준: {c['no']} {c['name']} ({c.latitude}, {c.longitude}) · 좌표 없는 유산 {int(H.latitude.isna().sum())}건은 계산 불가")
        print(f"  → {len(res)}건")
        for r in res.itertuples():
            print(f"  - {r.no} {r.name}  {r.m:.0f}m")
        out["C03"] = {"count": len(res), "heritages": [[r.no, r.name, round(r.m)] for r in res.itertuples()],
                      "no_coord": int(H.latitude.isna().sum())}
        nc = H[H.latitude.isna() | H.longitude.isna()]
        print(f"  [확인] 좌표 없는 유산 {len(nc)}건 — 종목별 {nc.kind_name.value_counts().to_dict()}")
        print("    " + ", ".join(f"{r.no} {r.name}" for r in nc.itertuples()))
        out["C03"]["no_coord_list"] = brief(nc)
        if raw_path:
            loc = {r["id"]: (r.get("ccbaLcad") or "").strip() for r in json.loads(Path(raw_path).read_text(encoding="utf-8"))}
            print("  [확인] 좌표 없는 유산의 소재지(ccbaLcad) — 첨성대 근처 동네(인왕동·교동·동부동·황남동·황오동·노동동 등)인지 본다")
            for r in nc.itertuples():
                print(f"    {r.no} {r.name} | {loc.get(r.heritage_id) or '(소재지 없음)'}")
            out["C03"]["no_coord_location"] = {r.no: loc.get(r.heritage_id, "") for r in nc.itertuples()}

    # ── C04 김유신과 관련된 유산과 종목 — TTL에는 MENTIONS_PERSON이 없으므로 전용 관계 + 설명문·이름 글자 검색(body CONTAINS)을 함께 본다
    pid_ = P[P.person_name == "김유신"].person_id.iloc[0]
    via: dict[str, set] = {}
    for t_, v in (("heritage_tomb_of", "TOMB_OF"), ("heritage_commemorates", "COMMEMORATES"), ("heritage_relic_of", "RELIC_OF"),
                  ("heritage_residence_of", "RESIDENCE_OF"), ("heritage_founded_by", "FOUNDED_BY"), ("heritage_completed_by", "COMPLETED_BY"),
                  ("heritage_posthumous", "POSTHUMOUS_CONTEXT")):
        d = rd(f, t_)
        for hid_ in d[d.person_id == pid_].heritage_id:
            via.setdefault(hid_, set()).add(v)
    rc_ = rd(f, "reign_context")
    for hid_ in rc_[(rc_.person_id == pid_) & (rc_.source_label == "Heritage")].source_id:
        via.setdefault(hid_, set()).add("REIGN_CONTEXT")
    in_text = H[H.overview.fillna("").str.contains("김유신") | H.name.str.contains("김유신")]
    ids = set(via) | set(in_text.heritage_id)
    sel = H[H.heritage_id.isin(ids)]
    print("\n── C04 김유신 관련 유산")
    print(f"  → {len(sel)}건 · 종목별 {sel.kind_name.value_counts().to_dict()} · 전용 관계만으로 잡히는 것 {len(via)}건 · 설명문·이름에 '김유신'이 있는 것 {len(in_text)}건")
    for r in sel.itertuples():
        print(f"  - {r.no} {r.name} [{r.kind_name}] 전용 관계 {sorted(via.get(r.heritage_id, [])) or '없음(글자 검색으로만)'}")
    out["C04"] = {"count": len(sel), "heritages": [[r.no, r.name, r.kind_name] for r in sel.itertuples()],
                  "by_kind": sel.kind_name.value_counts().to_dict(), "relation_only": len(via)}

    # ── C05 시대를 알 수 있는 것 중 가장 많은 시대와 그 시대의 유형
    en = E.set_index("era_id").era_name
    print("\n── C05 시대를 알 수 있는 유산 중 최다 시대")
    for label, d in (("연대 추정 포함(현재 그래프)", H), ("원문 시대만(연대 추정 롤백)", H[H.era_basis == "원문"])):
        d = d.dropna(subset=["era_id"])
        cnt = d.era_id.map(en).value_counts()
        top = cnt.index[0]
        t = d[d.era_id.map(en) == top].type_name.value_counts()
        print(f"  [{label}] 시대 있는 유산 {len(d)}건 · 시대별 {cnt.to_dict()}")
        print(f"    최다: {top} {cnt.iloc[0]}건 · 유형별 {t.to_dict()} · 최다 유형: {t.index[0]}({t.iloc[0]}건)")
        g = d[d.era_id.map(en) == top].gcode_name.value_counts()
        print(f"    [확인] {top}의 유형 1단(gcode_name)별: {g.to_dict()}")
        bc = d[d.era_id.map(en) == top].bcode_name.value_counts()
        print(f"    [확인] {top}의 분류 2단(bcode_name)별: {bc.to_dict()}")
        out.setdefault("C05", {})[label] = {"era_counts": cnt.to_dict(), "top_era": top, "types": t.to_dict(), "gcode": g.to_dict()}
    print(f"  (시대 관계가 없는 유산 {int(H.era_id.isna().sum())}건은 센 대상이 아님)")

    out["CQ"] = cq_baseline(f, H, T, O, E, P)

    (f / "baseline_common.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"\n저장 → {f / 'baseline_common.json'}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(Path(__file__).parent / "out"),
         sys.argv[2] if len(sys.argv) > 2 else None)
