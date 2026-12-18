"""기준값(baseline_common.json) ↔ 팀이 낸 답변 JSON 비교 — C01~C05 · Q01~Q05, 모두 10문항.

기준값은 heritage_baseline.py가 CSV로 센 값이다(우리 규칙 기반 그래프). 답변은 노트북 6-1 · 6-1b가 저장한
1조_common.json · 1조_cq.json 의 answer 글이다. LLM · Neo4j · 인터넷을 쓰지 않고, 글에서 유산 이름과 숫자를 규칙으로 읽어 비교한다.

실행(Team_GraphRAG 폴더에서):
    python compare_with_baseline.py --baseline out/baseline_common.json ^
        --results 결과/1조_common.json 결과/1조_cq.json --raw _data/heritage_raw.json --out 결과/비교

출력: <out>/compare_report.md(문항별 표) · <out>/compare_result.json(상세) · 화면 요약.

판정
  일치       기준값의 이름을 모두 말했고 더 말한 유산이 없고, 숫자도 모두 맞다
  일치(차이) 맞지 않는 곳이 모두 아래 KNOWN_DIFF(팀 정답지와 기준값이 서로 다르게 정한 곳)뿐이다
  일부       이름 재현율 50% 이상이거나 숫자 일부만 맞다
  틀림       그 밖
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

# 기준값과 팀 정답지(questions_v2.json)가 의도적으로 다르게 잡은 곳 — 이 차이만 있으면 '일치(차이)'로 본다.
KNOWN_DIFF = {
    "C04": {"optional": ["경주 선덕여왕릉"],
            "note": "선덕여왕릉은 설명문이 김유신을 인물 소개로만 언급해 팀 정답지는 제외, 기준값은 글자 언급이라 포함"},
    "C05": {"alt_numbers": {"era_count": [101, 102], "유적건조물": [75, 76]},
            "note": "yun 시대 규칙은 용강동 고분을 신라로 보아 통일신라 101(유적건조물 75), 기준값은 102(76)"},
    "Q02": {"allowed_extra": ["경주 황남동 금제 드리개", "경주 황남동 상감 유리구슬", "도기 서수형 명기"],
            "note": "'미추왕릉에서 발견'이라고만 쓴 유물을 정답지는 미추왕릉 지구 출토로 포함(10건), 기준값은 8건"},
    "Q05": {"optional": ["경주 분황사 당간지주", "경주 기림사 응진전", "경주기림사소장유물", "기림사진남루",
                         "경주 기림사 소조비로자나삼불좌상"],
            "allowed_extra": ["경주 분황사 당간지주", "경주 기림사 응진전", "경주기림사소장유물", "기림사진남루",
                              "경주 기림사 소조비로자나삼불좌상"],
            "note": "정답지는 사찰 창건과 개별 건물을 구분해 6건, 기준값은 11건(기림사·분황사 유산 포함)"},
}


def norm(s) -> str:
    s = unicodedata.normalize("NFC", str(s)).replace("ㆍ", "·").replace("‧", "·")
    return re.sub(r"\s+", "", s)


def plain(s: str) -> str:
    return unicodedata.normalize("NFC", s).replace("**", "").replace("`", "").replace("ㆍ", "·").replace("‧", "·")


def canon_id(v) -> str:
    m = re.fullmatch(r"([A-Za-z]+)0*(\d+)", str(v).strip())
    return f"{m[1].upper()}{int(m[2]):02d}" if m else str(v)


class Names:
    """답 글에서 유산 이름을 찾는다. 가장 긴 이름부터 겹치지 않게 고른다."""

    def __init__(self, raw: list[dict], extra_names: list[str]):
        orgs = {norm(r.get(k)) for r in raw for k in ("ccbaAdmin", "ccbaPoss") if r.get(k)}
        self.variants: dict[str, set] = {}
        for name in {r["ccbaMnm1"] for r in raw if r.get("ccbaMnm1")} | set(extra_names):
            full = norm(name)
            self.variants.setdefault(full, set()).add(name)
            short = full[2:] if name.startswith("경주") else None       # '경주 ' 를 뗀 이름은 기관 이름과 같으면 쓰지 않는다
            if short and len(short) >= 4 and short not in orgs:
                self.variants.setdefault(short, set()).add(name)

    def find(self, text: str, skip: str = "") -> set[str]:
        t = norm(plain(text))
        skip_n = norm(skip)
        taken, found = [], set()
        for v in sorted(self.variants, key=len, reverse=True):
            start = 0
            while (i := t.find(v, start)) >= 0:
                j = i + len(v)
                start = i + 1
                if any(i < b and a < j for a, b in taken):
                    continue
                if skip_n and v in skip_n:                       # 질문에 나온 이름은 답이 아니다
                    continue
                taken.append((i, j))
                found |= self.variants[v]
        return found


def num_after(text: str, label: str, width: int = 8) -> list[int]:
    t = plain(text)
    return [int(m.group(1).replace(",", "")) for m in re.finditer(re.escape(label) + r"[^\d\n]{0,%d}(\d[\d,]*)" % width, t)]


def has_number(text: str, n: int, unit: bool = True) -> bool:
    pat = r"(?<![\d,])" + str(n) + (r"\s*(?:건|곳|개|점)" if unit else r"(?![\d])")
    return re.search(pat, plain(text)) is not None


def name_check(expected: list[str], answer: str, names: Names, question: str, qid: str, allowed_extra=()) -> dict:
    exp = {e for e in expected}
    got = names.find(answer, skip=question)
    known = KNOWN_DIFF.get(qid, {})
    optional = set(known.get("optional", []))
    extra_ok = set(known.get("allowed_extra", [])) | set(allowed_extra)
    missing = sorted(exp - got)
    extra = sorted(got - exp)
    miss_hard = [m for m in missing if m not in optional]
    miss_soft = [m for m in missing if m in optional]
    extra_hard = [e for e in extra if e not in extra_ok]
    extra_soft = [e for e in extra if e in extra_ok]
    required = exp - optional
    return {"expected": len(exp), "matched": len(exp & got), "required": len(required),
            "matched_required": len(required & got), "missing": miss_hard, "missing_known": miss_soft,
            "extra": extra_hard, "extra_known": extra_soft,
            "recall": round(len(required & got) / len(required), 3) if required else None}


def count_check(label: str, n: int, ans: str) -> dict:
    """답이 'N건·곳·개'로 합계를 말했다면 그 값이 맞아야 하고, 아예 말하지 않았으면 감점하지 않는다(참고로만 표시)."""
    said = [int(m.replace(",", "")) for m in re.findall(
        r"(?:합계|총계|총|전체|모두|다음)[^\d\n]{0,8}(\d[\d,]*)\s*(?:건|곳|개)?", plain(ans))]
    if not said:
        return numeric(label, True, "답이 합계를 말하지 않음(감점 없음)")
    return numeric(label, n in said, f"답이 말한 건수 {said}")


def numeric(label: str, ok: bool, detail: str = "") -> dict:
    return {"check": label, "ok": bool(ok), "detail": detail}


def uniq(rows, idx=1):
    return list(dict.fromkeys(r[idx] for r in rows))


# ── 문항별 검사 ────────────────────────────────────────────────
def check_C01(b, ans, names, q):
    t = b["C01_taxonomy"]
    nums = [numeric(f"합계 {t['count']}건", has_number(ans, t["count"], unit=False) )]
    for kind, n in t["by_kind"].items():
        vals = num_after(ans, kind)
        nums.append(numeric(f"{kind} {n}", n in vals, f"답의 값 {vals}"))
    return None, nums


def check_C02(b, ans, names, q):
    exp = uniq(b["C02"]["heritages"])
    return name_check(exp, ans, names, q, "C02"), [count_check(f"합계 {b['C02']['count']}건", b["C02"]["count"], ans)]


def check_C03(b, ans, names, q):
    exp = uniq(b["C03"]["heritages"])
    return name_check(exp, ans, names, q, "C03"), [count_check(f"합계 {b['C03']['count']}건", b["C03"]["count"], ans)]


def check_C04(b, ans, names, q):
    exp = uniq(b["C04"]["heritages"])
    kinds = {}
    for _, nm, kind in b["C04"]["heritages"]:
        kinds[nm] = kind
    return name_check(exp, ans, names, q, "C04"), []


def check_C05(b, ans, names, q):
    cur = b["C05"]["연도 환산 포함(현재 그래프)"]
    alt = KNOWN_DIFF["C05"]["alt_numbers"]
    nums = [numeric(f"최다 시대 {cur['top_era']}", cur["top_era"] in plain(ans)),
            numeric("시대 건수", any(has_number(ans, n) or has_number(ans, n, unit=False) for n in alt["era_count"]),
                    f"허용 {alt['era_count']}")]
    for g, n in cur["gcode"].items():
        accept = alt.get(g, [n])
        vals = num_after(ans, g)
        nums.append(numeric(f"{g} {n}", any(v in accept for v in vals), f"답의 값 {vals}, 허용 {accept}"))
    return None, nums


def check_Q01(b, ans, names, q):
    pairs = b["CQ"]["Q01"]["by_person"]
    exp_h = sorted({v[0] for d in pairs.values() for v in d.values()})
    res = name_check(exp_h, ans, names, q, "Q01")
    pers = list(pairs)
    got_p = [p for p in pers if p in plain(ans)]
    nums = [numeric(f"인물 {len(pers)}명 언급", len(got_p) == len(pers), f"빠진 인물 {sorted(set(pers) - set(got_p))}")]
    return res, nums


def check_Q02(b, ans, names, q):
    exp, per = [], {}
    for site, rows in b["CQ"]["Q02"].items():
        per[site] = len(rows)
        exp += [r[1] for r in rows]
    res = name_check(list(dict.fromkeys(exp)), ans, names, q, "Q02")
    nums = [numeric("관리기관 국립경주박물관", "국립경주박물관" in plain(ans))]
    for site in per:
        nums.append(numeric(f"출토지 {site} 언급", site.replace(" 지구", "") in plain(ans)))
    return res, nums


def check_Q03(b, ans, names, q):
    d = b["CQ"]["Q03"]
    non_city = [r[1] for r in d["non_city"]]
    res = name_check(non_city, ans, names, q, "Q03")
    nums = [count_check(f"합계 {d['total']}건", d["total"], ans)]
    text = plain(ans)
    for org, kinds in d["by_org_kind"].items():
        tot = sum(kinds.values())
        line = next((ln for ln in text.splitlines() if org in ln and (org != "불국사" or "불국사박물관" not in ln)), "")
        nums.append(numeric(f"{org} 합계 {tot}", has_number(line, tot) or has_number(line, tot, unit=False), line[:60]))
    nums.append(numeric("전체 통일신라 101건을 총계로 답하지 않음", not re.search(r"(?:총|합계|모두)[^\n]{0,8}101", text)))
    return res, nums


def check_Q04(b, ans, names, q):
    sit, tower, org1, rno, relic, org2 = b["CQ"]["Q04"][0]
    text = plain(ans)
    nums = [numeric(f"사찰 {sit}", sit in text),
            numeric(f"석탑 {tower}", norm(tower) in norm(text)),
            numeric(f"유물 {relic}", norm(relic) in norm(text)),
            numeric(f"석탑 관리 {org1}", org1 in text), numeric(f"유물 관리 {org2}", org2 in text)]
    return None, nums


def check_Q05(b, ans, names, q):
    exp = uniq(b["CQ"]["Q05"]["heritages"])
    res = name_check(exp, ans, names, q, "Q05")
    text = plain(ans)
    nums = [numeric("황룡사지 완성(645) 언급", "645" in text and re.search(r"완성|완공", text) is not None)]
    return res, nums


CHECKS = {"C01": check_C01, "C02": check_C02, "C03": check_C03, "C04": check_C04, "C05": check_C05,
          "Q01": check_Q01, "Q02": check_Q02, "Q03": check_Q03, "Q04": check_Q04, "Q05": check_Q05}


def verdict(qid: str, names_res, nums) -> str:
    bad_n = [n for n in nums if not n["ok"]]
    if names_res is None:
        hard_name_fail, recall = False, 1.0
    else:
        hard_name_fail = bool(names_res["missing"] or names_res["extra"])
        recall = names_res["recall"] if names_res["recall"] is not None else 1.0
    if not hard_name_fail and not bad_n:
        known = names_res and (names_res["missing_known"] or names_res["extra_known"]) or qid in ("C05",)
        return "일치(차이)" if known else "일치"
    n_req = names_res["required"] if names_res else 0
    n_hit = names_res["matched_required"] if names_res else 0
    penalty = len(names_res["extra"]) if names_res else 0
    score = (n_hit + len(nums) - len(bad_n) - penalty) / ((n_req + len(nums)) or 1)
    return "일부" if score >= 0.5 else "틀림"


def read_json(p):
    return json.loads(Path(p).read_text(encoding="utf-8-sig"))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--baseline", type=Path, required=True, help="heritage_baseline.py가 만든 baseline_common.json")
    ap.add_argument("--results", type=Path, nargs="+", required=True, help="1조_common.json 1조_cq.json")
    ap.add_argument("--raw", type=Path, help="heritage_raw.json (유산 이름 목록 — 없으면 기준값의 이름만 찾는다)")
    ap.add_argument("--out", type=Path, default=Path("비교"), help="보고서 폴더")
    args = ap.parse_args(argv)

    base = read_json(args.baseline)
    raw = read_json(args.raw) if args.raw and args.raw.is_file() else []
    base_names = []
    for k in ("C02", "C03", "C04"):
        base_names += [r[1] for r in base[k]["heritages"]]
    base_names += [r[1] for r in base["C01_taxonomy"]["heritages"]]
    base_names += [r[1] for rows in base["CQ"]["Q02"].values() for r in rows]
    base_names += [r[1] for r in base["CQ"]["Q03"]["non_city"]]
    base_names += [r[1] for r in base["CQ"]["Q05"]["heritages"]]
    base_names += [v[0] for d in base["CQ"]["Q01"]["by_person"].values() for v in d.values()]
    names = Names(raw, base_names)

    rows = {}
    for path in args.results:
        data = read_json(path)
        for r in data["results"]:
            rows[canon_id(r["id"])] = r
    out, lines = [], ["# 기준값 ↔ 팀 답변 비교", "",
                      f"기준값: `{args.baseline}` · 답변: " + ", ".join(f"`{p}`" for p in args.results), "",
                      "| ID | 판정 | 이름 재현율 | 빠진 이름 | 더 말한 유산 | 숫자 검사 | 알려진 차이 |", "|---|---|---:|---|---|---|---|"]
    counts = {}
    for qid, fn in CHECKS.items():
        row = rows.get(qid)
        if row is None:
            out.append({"id": qid, "verdict": "없음"})
            counts["없음"] = counts.get("없음", 0) + 1
            lines.append(f"| {qid} | 없음 | | | | | 답변 JSON에 이 문항이 없다 |")
            continue
        ans = row.get("answer") or ""
        names_res, nums = fn(base, ans, names, row.get("question", ""))
        v = verdict(qid, names_res, nums)
        counts[v] = counts.get(v, 0) + 1
        ok = sum(n["ok"] for n in nums)
        out.append({"id": qid, "verdict": v, "names": names_res, "numbers": nums, "question": row.get("question"),
                    "cypher_rows": row.get("cypher_rows"), "tries": row.get("tries")})
        miss = ", ".join((names_res or {}).get("missing", [])) or "-"
        extra = ", ".join((names_res or {}).get("extra", [])) or "-"
        known = KNOWN_DIFF.get(qid, {}).get("note", "")
        known_hit = ""
        if names_res and (names_res["missing_known"] or names_res["extra_known"]):
            known_hit = "(해당) "
        recall = f"{names_res['recall']:.0%} ({names_res['matched_required']}/{names_res['required']})" if names_res and names_res["recall"] is not None else "-"
        failed = "; ".join(f"{n['check']}" for n in nums if not n["ok"]) or "모두 통과"
        lines.append(f"| {qid} | **{v}** | {recall} | {miss} | {extra} | {ok}/{len(nums)} · {failed if ok != len(nums) else '모두 통과'} | {known_hit}{known} |")
    lines += ["", "요약: " + " · ".join(f"{k} {n}" for k, n in counts.items()), "",
              "해석: '일치(차이)'는 팀 정답지와 기준값이 의도적으로 다르게 정한 곳(KNOWN_DIFF)에서만 어긋난 경우입니다.",
              "'빠진 이름'은 기준값에는 있는데 답에 없는 유산, '더 말한 유산'은 답에는 있는데 기준값에 없는 유산입니다(질문에 나온 이름 제외)."]
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "compare_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (args.out / "compare_result.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n".join(lines))
    print(f"\n저장 → {args.out / 'compare_report.md'} · {args.out / 'compare_result.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
