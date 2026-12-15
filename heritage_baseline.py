"""공통 질문 C01~C05의 기준값(정답 후보)을 전처리 CSV(out/*.csv)로 센다 — Neo4j 결과와 맞춰 볼 기준.
실행: python heritage_baseline.py [전처리 출력 폴더(기본 out)] [원본 heritage_raw.json(선택)]
      (먼저 heritage_preprocess.py를 돌려 CSV를 만든다. 원본 경로를 주면 C01의 원본 분류 조합도 출력한다)
결과는 화면에 출력하고 <폴더>/baseline_common.json 에도 저장한다.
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


def rd(folder: Path, name: str) -> pd.DataFrame:
    return pd.read_csv(folder / f"{name}.csv", encoding="utf-8-sig", dtype={"heritage_id": str, "no": str})


def main(folder: str, raw_path: str | None = None) -> None:
    f = Path(folder)
    H, T, O, E = rd(f, "heritages"), rd(f, "types"), rd(f, "organizations"), rd(f, "eras")
    HP, P, HO = rd(f, "heritage_person"), rd(f, "persons"), rd(f, "heritage_owner")
    out: dict = {}
    H = H.merge(T[["type_id", "type_name", "gcode_name"]], on="type_id", how="left")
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

    # ── C04 김유신과 관련된 유산과 종목
    pid = P[P.person_name == "김유신"].person_id
    hp = HP[HP.person_id.isin(pid)]
    ids = set(hp.heritage_id)
    sel = H[H.heritage_id.isin(ids)]
    print("\n── C04 김유신 관련 유산")
    print(f"  → {len(sel)}건 · 종목별 {sel.kind_name.value_counts().to_dict()}")
    for r in sel.itertuples():
        roles = sorted(hp[hp.heritage_id == r.heritage_id].role_est.unique())
        print(f"  - {r.no} {r.name} [{r.kind_name}] 역할 {roles}")
    out["C04"] = {"count": len(sel), "heritages": [[r.no, r.name, r.kind_name] for r in sel.itertuples()],
                  "by_kind": sel.kind_name.value_counts().to_dict()}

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

    (f / "baseline_common.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"\n저장 → {f / 'baseline_common.json'}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(Path(__file__).parent / "out"),
         sys.argv[2] if len(sys.argv) > 2 else None)
