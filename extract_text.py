"""
설명문(content) → 인물·장소·사건 트리플 추출 → 출처 검증 → 이름 통일 → 그래프에 붙이기
(gyeongju_heritage_schema.ttl의 관계 13종)

  python extract_text.py --test         # 시험: 여러 유형이 섞인 14건만 추출(그래프는 안 건드림)
  python extract_text.py --limit 10     # 시험: 앞 10건만 추출해 결과/extracted_raw.json 저장 (그래프는 안 건드림)
  python extract_text.py                # 전체 추출 → 이름 통일 → 그래프에 붙이기
  python extract_text.py --attach-only  # 저장된 추출 결과로 그래프에 다시 붙이기만(추출 LLM 호출 없음)
  (--recanon 을 붙이면 이름 통일을 LLM으로 다시 한다)

만드는 파일 (모두 결과/ 폴더)
  extracted_raw.json    LLM이 뽑은 그대로 + 검증 결과. 전체 추출 때만 새로 쓰고, --attach-only는 이것을 읽는다
  name_maps.json        이름 통일 결과(예: 김유신 장군 → 김유신). 처음 한 번 만든 뒤 재사용(--recanon이면 다시 만든다)
  reigns.json           왕의 재위 연도(LLM 일반 지식). 처음 한 번 만든 뒤 재사용, 새 인물만 더 묻는다
  extracted_final.json  검증 · 이름 통일 · 수동 보정을 거쳐 실제로 그래프에 붙인 트리플. 붙일 때마다 새로 쓴다
  → 다른 PC에서 같은 그래프를 만들려면 extracted_raw.json · name_maps.json · reigns.json 세 개가 있어야 한다
"""
import difflib
import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Literal, Optional

from dotenv import load_dotenv
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI
from neo4j import GraphDatabase
from pydantic import BaseModel, Field

BASE = Path(__file__).parent
OUT = BASE / "결과"
OUT.mkdir(exist_ok=True)
RAW_PATH = OUT / "extracted_raw.json"          # LLM이 뽑은 그대로 + 검증 결과
FINAL_PATH = OUT / "extracted_final.json"      # 검증 통과 + 이름 통일 후 그래프에 붙인 것
load_dotenv(BASE / ".env")

MODEL = "gpt-6-luna"
llm = ChatOpenAI(model=MODEL, reasoning_effort="none", temperature=0)
heritage = json.loads((BASE / "_data" / "heritage_raw.json").read_text(encoding="utf-8"))
HERITAGE = {h["id"]: h for h in heritage}
CHUNKS = defaultdict(list)          # 유산 id → 설명문 청크(순서대로). 관계 속성 evidenceid(근거 구절이 든 청크 id)를 찾는 데 쓴다
for c in sorted(json.loads((BASE / "_data" / "heritage_chunks.json").read_text(encoding="utf-8")),
                key=lambda c: (c["heritage_id"], c["order"])):
    CHUNKS[c["heritage_id"]].append(c)

# ---------------------------------------------------------------------
# 1. 추출 틀 — TTL에서 설명문으로 붙이는 관계 13종
#    저장된 추출 결과(extracted_raw.json)는 예전 관계 이름으로 되어 있어 붙일 때 OLD_NAMES로 바꾼다.
#    TTL에 없는 관계(예전 MENTIONS_PERSON · POSTHUMOUS_CONTEXT 등)는 붙일 때 버린다.
# ---------------------------------------------------------------------
REL_HERITAGE_SITE = ("LOCATED_IN", "REPRESENTS", "EXCAVATED_FROM")
REL_HERITAGE_PERSON = ("TOMB_OF", "COMMEMORATES", "FOUNDED_BY", "COMPLETED_BY", "DURING_REIGN_OF",
                       "BELONGED_TO", "RESIDENCE_OF")
REL_HERITAGE_EVENT = ("RELATED_TO",)
RELATIONS = REL_HERITAGE_SITE + REL_HERITAGE_PERSON + REL_HERITAGE_EVENT + ("FOUND_IN", "PARTICIPATED_IN")
OLD_NAMES = {"PART_OF_SITE": "LOCATED_IN", "REPRESENTS_SITE": "REPRESENTS", "RELIC_OF": "BELONGED_TO",   # 예전 이름 → TTL 이름
             "REIGN_CONTEXT": "DURING_REIGN_OF", "RELATED_EVENT": "RELATED_TO"}

# 관계 → (허용하는 주어 종류, 목적어 종류)
DOMAIN_RANGE = {**{r: ("이 유산", "Site") for r in REL_HERITAGE_SITE},
                **{r: ("이 유산", "Person") for r in REL_HERITAGE_PERSON},
                **{r: ("이 유산", "Event") for r in REL_HERITAGE_EVENT},
                "FOUND_IN": ("이 유산", "Heritage"),
                "PARTICIPATED_IN": ("인물", "Event")}
ALLOWED_SUBJECT = {r: {d} for r, (d, _) in DOMAIN_RANGE.items()}
ALLOWED_SUBJECT["DURING_REIGN_OF"] = {"이 유산", "장소"}       # TTL: Heritage 또는 Site에서 출발


class Triple(BaseModel):
    subject_kind: Literal["이 유산", "인물", "장소"] = Field(description="주어. 대부분 '이 유산'. PARTICIPATED_IN은 '인물', 장소의 DURING_REIGN_OF는 '장소'")
    subject: Optional[str] = Field(None, description="주어가 '이 유산'이 아니면 그 인물·장소 이름. '이 유산'이면 null")
    relation: Literal[RELATIONS] = Field(description="관계 이름")
    object: str = Field(description="대상 이름(통일 규칙에 맞춰)")
    object_kind: Literal["Person", "Site", "Event", "Heritage"] = Field(description="대상 종류")
    evidence: str = Field(description="근거 구절 — 설명문의 글자를 바꾸지 않고 그대로 옮긴다(한두 문장 이내)")
    role: Optional[str] = Field(None, description="PARTICIPATED_IN: 근거로 확인한 역할(예: 의병, 의병장, 평정)")
    kind: Optional[Literal["건립", "창건", "완성", "사건", "기타"]] = Field(None, description="DURING_REIGN_OF의 연결 유형")
    year: Optional[int] = Field(None, description="DURING_REIGN_OF: 설명문에 적힌 연도(서기). 없으면 null")
    area: Optional[str] = Field(None, description="PARTICIPATED_IN: 설명문에 적힌 활동지")
    findspot_raw: Optional[str] = Field(None, description="EXCAVATED_FROM: 설명문의 출토지 표기 그대로")
    part: Optional[str] = Field(None, description="EXCAVATED_FROM: 유산 중 일부만 해당하면 그 부분(예: '2점 중 1점')")


class Extracted(BaseModel):
    triples: list[Triple] = Field(description="설명문에 근거가 있는 것만. 없으면 빈 목록")


EXTRACT_SYSTEM = """경주 문화유산 하나의 설명문을 읽고, 이 유산과 인물·장소·사건 사이의 관계를 뽑습니다.

[관계 — 이 유산 → 장소(Site: 사찰·절터·유적·무덤·출토지·박물관)]
- LOCATED_IN: 이 유산이 그 사찰·유적 안에 있거나 그 일부다 (예: 불국사 다보탑 → 불국사, 감은사지 삼층석탑 → 감은사)
- REPRESENTS: 이 유산 자체가 그 장소 전체를 대표해 지정된 것이다 (예: 경주 양동마을 → 양동마을, 경주 남산 일원 → 남산, 절터 경주 감은사지 → 감은사)
- EXCAVATED_FROM: 이 유물이 그곳에서 출토·발굴되었다. findspot_raw에 설명문 표기, 일부만이면 part
[관계 — 이 유산 → 다른 유산(Heritage)]
- FOUND_IN: 이 유산(유물) 자신이 다른 유산(주로 석탑) 안에서 발견되었다 (예: 사리장엄구 → 불국사 삼층석탑, 근거 '서탑 3층 탑신').
  이 유산 '안에서' 다른 유물이 발견되었다는 문장은 FOUND_IN이 아니다 — 뽑지 않는다
[관계 — 이 유산 → 인물(Person: 왕·왕비·장군·승려·학자·의병 등 역사 인물. 부처·보살·신·불상 이름은 인물이 아니다)]
- TOMB_OF: 이 유산이 그 인물의 무덤이다
- COMMEMORATES: 그 인물을 기리는 곳·것이다(사당·서원 향사·비석·추모)
- FOUNDED_BY: 그 인물이 실제로 처음 건립·창건을 시작했다
- COMPLETED_BY: 그 인물이 처음 건립을 완성했다
  (다시 지은·고친 사람(중건·중수·보수), 책·문서·글의 저자·편찬자는 뽑지 않는다)
- DURING_REIGN_OF: 이 유산 자체가 그 왕의 재위기에 건립·창건되었거나 사건이 있었다. 창건한 사람이 아니라 '그때의 왕'이다. kind(건립·창건·완성·사건), year.
  그 왕이 이미 FOUNDED_BY·COMPLETED_BY라면 DURING_REIGN_OF를 따로 쓰지 않는다.
  이 유산이 아니라 이 유산이 있는 절(예: 불국사)의 창건 이야기라면 아래 '장소 → 왕' DURING_REIGN_OF로 뽑는다
- BELONGED_TO: 이 유산이 그 인물의 유품이다 (예: 최진립전적및유품 → 최진립)
- RESIDENCE_OF: 이 유산이 그 인물이 살았던 집·집터다 (예: 경주 월암종택 → 김호)
- 위 어디에도 맞지 않는 인물(글씨·저자·화원·가족·이름만 나오는 사람 등)은 뽑지 않는다
[관계 — 이 유산 → 사건(Event: 이름이 붙은 역사 사건 — 전쟁·난·변란·침입. 예: 임진왜란, 정유재란, 병자호란, 비담의 난, 몽골 침입, 삼국통일 전쟁)]
- 시대 이름(일제강점기), 전설·설화, 창건·중수·보수·해체, 도굴, 지정·등재, 발굴 조사는 사건으로 뽑지 않는다
- RELATED_TO: 그 사건과 관련된다 (예: 경주 명활성 → 비담의 난)
[주어가 '이 유산'이 아닌 관계]
- PARTICIPATED_IN: 인물 → 사건. subject_kind='인물', subject=인물 이름 (예: 최진립 → 임진왜란, role='의병')
- DURING_REIGN_OF: 장소 → 왕. 설명문에 나오는 다른 사찰·장소가 그 왕의 재위기에 창건된 경우. subject_kind='장소', subject=장소 이름 (예: 분황사 → 선덕여왕, year 634)

[이름 통일 규칙]
- 왕은 '선덕여왕', '문무왕', '경덕왕'처럼 시호+왕(문무대왕→문무왕, 선덕왕(여왕)→선덕여왕). 조선 왕도 '세종', '영조'처럼 묘호만
- 사람은 이름(성명)만 쓴다. 호·직함을 붙이지 않는다(예: '회재 이언적' → '이언적')
- 장소는 고유 이름만, 앞의 '경주'를 뺀다(예: '경주 황룡사지' → '황룡사지', '국립경주박물관'은 그대로)
- 사건은 '임진왜란', '정유재란', '병자호란', '비담의 난'처럼 널리 쓰는 이름. 임진왜란과 병자호란은 따로 둔다
- 이 유산 자신을 대상으로 뽑지 않는다

[지킬 것]
- 설명문에 근거가 있는 것만 뽑는다. 상식으로 아는 것을 덧붙이지 않는다
- evidence는 설명문의 글자를 그대로 옮긴다(띄어쓰기·문장부호까지)
- 같은 대상·같은 관계는 한 번만"""

extractor = ChatPromptTemplate.from_messages(
    [("system", EXTRACT_SYSTEM), ("human", "[유산] {name}\n[설명문]\n{content}")]
) | llm.with_structured_output(Extracted)

squash = lambda s: re.sub(r"\s+", "", s or "")
NOT_PERSON = re.compile(r"(불|여래|보살|관음|나한|천왕|불상)$")


def check(h: dict, t: dict) -> str:
    """통과하면 '', 아니면 버리는 이유"""
    if not t["evidence"].strip() or squash(t["evidence"]) not in squash(h["content"]):
        return "근거 구절이 설명문에 없음"
    dom, rng = DOMAIN_RANGE[t["relation"]]
    if t["object_kind"] == "Person" and NOT_PERSON.search(t["object"].strip()):
        return "인물 아님(부처·보살)"
    if t["subject_kind"] not in ALLOWED_SUBJECT[t["relation"]]:
        return f"주어 종류 불일치({t['subject_kind']})"
    if t["subject_kind"] != "이 유산" and not (t.get("subject") or "").strip():
        return "주어 이름 없음"
    if t["object_kind"] != rng:
        return f"대상 종류 불일치({t['object_kind']}≠{rng})"
    return ""


TEST_KEYS = ["임진왜란", "출토", "사리", "향사", "서원", "왕릉", "옮겨", "병자호란"]


def extract(limit: int | None, test: bool = False):
    targets = [h for h in heritage if h.get("content")][:limit]
    if test:
        picked = targets[:6]
        for k in TEST_KEYS:
            picked += [h for h in heritage if h.get("content") and k in h["content"] and h not in picked][:1]
        targets = picked
    print(f"추출: 유산 {len(targets)}건 (LLM {len(targets)}회)")
    results = extractor.batch([{"name": h["ccbaMnm1"], "content": h["content"]} for h in targets],
                              config={"max_concurrency": 8}, return_exceptions=True)
    raw = []
    for h, res in zip(targets, results):
        if isinstance(res, Exception):
            raw.append({"id": h["id"], "name": h["ccbaMnm1"], "error": str(res)[:300], "triples": []})
            continue
        ts = []
        for t in res.triples:
            d = t.model_dump()
            d["drop"] = check(h, d)
            ts.append(d)
        raw.append({"id": h["id"], "name": h["ccbaMnm1"], "triples": ts})
    RAW_PATH.write_text(json.dumps(raw, ensure_ascii=False, indent=1), encoding="utf-8")
    all_t = [t for r in raw for t in r["triples"]]
    kept = [t for t in all_t if not t["drop"]]
    print(f"트리플 {len(all_t)}개 → 남김 {len(kept)}개 · 버림 {len(all_t) - len(kept)}개 · LLM 오류 {sum(1 for r in raw if r.get('error'))}건")
    print("버린 이유:", Counter(t["drop"].split("(")[0] for t in all_t if t["drop"]).most_common())
    print("관계별(남김):", Counter(t["relation"] for t in kept).most_common())
    print("저장 →", RAW_PATH)
    return raw


# ---------------------------------------------------------------------
# 2. 이름 통일 — 종류별 이름 목록을 LLM에게 보여 주고 '확실히 같은 대상'만 묶는다
# ---------------------------------------------------------------------
class Group(BaseModel):
    canonical: str = Field(description="대표 이름(통일 규칙에 맞는 것)")
    members: list[str] = Field(description="같은 대상을 가리키는 이름들(대표 이름 포함)")


class Groups(BaseModel):
    groups: list[Group] = Field(description="두 개 이상이 묶이는 무리만. 혼자인 이름은 넣지 않는다")


CANON_SYSTEM = """아래는 경주 문화유산 설명문에서 뽑은 {kind} 이름 목록입니다. 같은 대상을 가리키는 다른 표기를 묶습니다.
- 확실히 같은 대상일 때만 묶습니다(예: 문무왕·문무대왕, 이언적·회재 이언적). 비슷하지만 다른 대상은 묶지 않습니다
  (예: 황룡사와 황룡사지는 같은 절이므로 묶되, 불국사와 불국사박물관은 다르므로 묶지 않습니다. 임진왜란과 정유재란·병자호란은 묶지 않습니다)
- 대표 이름은 목록에 있는 이름 가운데 고르고, 왕은 '시호+왕', 사람은 성명, 장소는 앞의 '경주'를 뺀 고유 이름으로 고릅니다"""
canon_chain = ChatPromptTemplate.from_messages([("system", CANON_SYSTEM), ("human", "{names}")]) | llm.with_structured_output(Groups)


def canonical_maps(kept: list[dict]) -> dict[str, dict[str, str]]:
    names = defaultdict(Counter)
    for t in kept:
        if t["object_kind"] != "Heritage":
            names[t["object_kind"]][t["object"].strip()] += 1
        if t["subject_kind"] == "인물":
            names["Person"][t["subject"].strip()] += 1
        if t["subject_kind"] == "장소":
            names["Site"][t["subject"].strip()] += 1
    maps = {}
    kor = {"Person": "인물", "Site": "장소", "Event": "사건"}
    for kind, cnt in names.items():
        lst = sorted(cnt)
        res = canon_chain.invoke({"kind": kor[kind], "names": "\n".join(lst)})
        m = {}
        for g in res.groups:
            if g.canonical not in cnt:            # 목록 밖 이름은 쓰지 않는다
                g.canonical = max(g.members, key=lambda x: cnt.get(x, 0))
            for x in g.members:
                if x in cnt and x != g.canonical:
                    m[x] = g.canonical
        maps[kind] = m
        print(f"이름 통일 {kor[kind]}: {len(lst)}개 → {len(set(m.get(x, x) for x in lst))}개 · 묶음 {[(a, b) for a, b in m.items()][:12]}")
    return maps


# ---------------------------------------------------------------------
# 3. 왕의 재위 연도 — 설명문이 아니라 LLM 일반 지식이므로 출처를 따로 표시한다
# ---------------------------------------------------------------------
class Reign(BaseModel):
    name: str
    reignStart: int
    reignEnd: int


class Reigns(BaseModel):
    kings: list[Reign] = Field(description="목록 가운데 한국의 왕(신라·고려·조선 등)만, 재위 시작·끝 연도(서기)")


reign_chain = ChatPromptTemplate.from_messages([
    ("system", "아래 인물 목록 가운데 신라·고구려·백제·고려·조선의 왕(여왕 포함)만 골라 재위 시작·끝 연도(서기)를 적습니다. "
               "왕이 아니거나 확실하지 않으면 넣지 않습니다."),
    ("human", "{names}")]) | llm.with_structured_output(Reigns)


# ---------------------------------------------------------------------
# 3-1. 수동 보정 — 전체 추출 결과를 사람이 근거와 대조해 고친 것
# ---------------------------------------------------------------------
NAMES_PATH = OUT / "name_maps.json"     # LLM 이름 통일 결과(한 번 만든 뒤 재사용 — 다시 붙여도 같은 그래프)
MANUAL_RAW = {          # 뽑힌 이름 그대로 → 고친 이름 (LLM 이름 통일보다 먼저)
    "Person": {"익재": "이제현",                       # 구강서원 '익재영정·익재집' — 익재는 이제현의 호
               "박씨 시조 임금": "박혁거세", "석씨 시조 임금": "탈해왕",   # 숭신전 '3성 시조 임금(박, 석, 김)'
               "탈해": "탈해왕", "무열왕": "태종무열왕", "태종 무열왕": "태종무열왕"},
    "Site": {"미추왕릉": "미추왕릉 지구"},   # TTL: 출토지 표기 '미추왕릉 · 미추왕릉 지구 · C지구 제3호 무덤'은 장소 하나(미추왕릉 지구), 원문 표기는 findspotRaw
}
DROP_NAMES = {          # 인물·사건이 아니거나 누구인지 확정할 수 없는 이름
    "Person": {"김씨 시조 임금",     # 김알지인지 미추왕인지 설명문으로 확정 불가
               "삼국유사", "통일신라", "통일신라시대", "미상", "알 수 없음", "이름 미상", "일본인", "경주 주민들",
               "경상도 유림", "국립경주문화유산연구소", "경주이씨 양월문중", "여강 이씨 문중", "장씨부인 묘우",
               "김씨", "손씨", "이씨", "오씨", "손정호의 4대조", "손정호의 5대조"},
    "Event": {"일제강점기", "일제시대", "도굴", "전쟁"},
}
MANUAL_TRIPLES = [     # 사람이 근거를 확인하고 더하거나 고친 것 — source='manual'. 같은 (주어, 관계, 대상)의 LLM 추출은 이것으로 바꾼다
    {"id": "13-37-0000470000000", "subject_kind": "인물", "subject": "김유신", "relation": "PARTICIPATED_IN",
     "object": "비담의 난", "object_kind": "Event", "role": "평정",
     "evidence": "선덕여왕 때는 비담(毗曇)이 이 곳을 근거로 반란을 일으켰으나 김유신이 평정하기도 했으며"},     # 경주 명활성
    {"id": "13-37-0000470000000", "subject_kind": "이 유산", "subject": None, "relation": "DURING_REIGN_OF",
     "object": "선덕여왕", "object_kind": "Person", "kind": "사건",
     "evidence": "선덕여왕 때는 비담(毗曇)이 이 곳을 근거로 반란을 일으켰으나"},                                  # 경주 명활성
    {"id": "13-37-0000250000000", "subject_kind": "이 유산", "subject": None, "relation": "DURING_REIGN_OF",
     "object": "선덕여왕", "object_kind": "Person", "kind": "사건",
     "evidence": "선덕여왕 때 백제군이 이 산을 넘어 옥문곡(일명 여근곡)까지 침입한"},                              # 경주 부산성
    {"id": "31-37-0006040000000", "subject_kind": "인물", "subject": "김석견", "relation": "PARTICIPATED_IN",
     "object": "임진왜란", "object_kind": "Event", "role": "의병",
     "evidence": "김석견은 임진왜란 당시 세 아들과 함께 의병을 일으켜"},                                           # 경주 두산서당
    {"id": "18-37-0000340000000", "subject_kind": "인물", "subject": "김호", "relation": "PARTICIPATED_IN",
     "object": "임진왜란", "object_kind": "Event", "role": "의병장",
     "evidence": "임진왜란때 의병장으로 순국한 김호 장군(1534~1592)의 고택"},                                      # 경주 월암종택(LLM은 '공을 세움')
    {"id": "24-37-0000990000000", "subject_kind": "이 유산", "subject": None, "relation": "RESIDENCE_OF",
     "object": "최진립", "object_kind": "Person",
     "evidence": "정무공 최진립(1568∼1636)이 살았던 곳으로"},                                                      # 충의당
    # 2-② 원문이 '미추왕릉 지구에 있는 … 황남대총'이라고 쓴 황남대총 유물 — 미추왕릉 지구 출토로도 잇는다(황남대총 출토는 그대로)
    *[{"id": i, "subject_kind": "이 유산", "subject": None, "relation": "EXCAVATED_FROM", "object": "미추왕릉 지구",
       "object_kind": "Site", "findspot_raw": "경주시 황남동 미추왕릉 지구", "evidence": ev} for i, ev in [
        ("11-37-0001940000000", "경주시 황남동 미추왕릉 지구에 있는 삼국시대 신라 무덤인 황남대총에서 발견된"),   # 황남대총 남분 금목걸이
        ("12-37-0006320000000", "경주시 황남동 미추왕릉 지구에 있는 삼국시대 신라 무덤인 황남대총에서 발견된"),   # 황남대총 남분 은제 팔뚝가리개
        ("12-37-0006230000000", "경주시 황남동 미추왕릉 지구에 있는 신라 무덤인 황남대총은"),                       # 황남대총 북분 금팔찌 및 금반지
        ("12-37-0006260000000", "경주시 황남동 미추왕릉 지구에 있는 삼국시대 신라 무덤인 황남대총에서 발견된")]],  # 황남대총 북분 금제 고배
    # 5-① 황룡사 9층 목탑 — 선덕여왕 12년(643)에 짓기 시작해 645년 완공
    {"id": "13-37-0000060000000", "subject_kind": "이 유산", "subject": None, "relation": "DURING_REIGN_OF",
     "object": "선덕여왕", "object_kind": "Person", "kind": "완성", "year": 645,
     "evidence": "선덕여왕 12년(643)에는 당나라에서 유학하고 돌아온 자장의 권유로 외적의 침입을 막기위한 바램의 9층 목탑을 짓게 되는데, 각 층마다 적국을 상징하도록 하였으며, 백제의 장인 아비지에 의해 645년에 완공되었다."},  # 경주 황룡사지
    # 5-② 분황사 창건(634) — 절터 유산에 바로 잇는다
    {"id": "13-37-0005480000000", "subject_kind": "이 유산", "subject": None, "relation": "DURING_REIGN_OF",
     "object": "선덕여왕", "object_kind": "Person", "kind": "창건", "year": 634,
     "evidence": "‘분황사’는 선덕여왕 3년(634)에 창건되었으며"},                                                    # 경주 분황사지
    # 5-③(가) 흥륜사지 — 근거를 '영묘사터' 문장으로(LLM은 불상을 만든 문장으로 '건립'), 설로만 전하므로 kind '창건(설)'
    {"id": "13-37-0000150000000", "subject_kind": "이 유산", "subject": None, "relation": "DURING_REIGN_OF",
     "object": "선덕여왕", "object_kind": "Person", "kind": "창건(설)",
     "evidence": "‘영묘사’라고 새겨진 기와조각이 출토되어 선덕여왕 때 창건된 영묘사터로 보기도 한다."},              # 경주 흥륜사지
]
DROP_TRIPLES = {        # LLM 추출 가운데 사람이 보고 뺀 것 — (유산 id, 관계, 대상)
    ("24-37-0000990000000", "COMMEMORATES", "최진립"),     # 충의당 — 기리는 곳이 아니라 최진립이 살았던 집(위 RESIDENCE_OF)
    ("12-37-0006230000000", "LOCATED_IN", "미추왕릉 지구"),  # 황남대총 북분 금팔찌 및 금반지 — 소속이 아니라 출토(위 EXCAVATED_FROM)
    ("12-37-0006260000000", "LOCATED_IN", "미추왕릉 지구"),  # 황남대총 북분 금제 고배 — 〃
    ("13-37-0000070000000", "LOCATED_IN", "황룡사"),        # 경주 망덕사지 — '황룡사 … 와 함께 중요한 사찰' 비교 문장
    ("21-37-0006080000000", "LOCATED_IN", "분황사"),        # 경주 사천왕사지 당간지주 — '분황사 당간지주 이후' 비교 문장
    # A-1 비교 · 이웃 문장을 '속한다'로 뽑은 것
    ("13-37-0000300000000", "LOCATED_IN", "성덕왕릉"),      # 경주 흥덕왕릉 — '성덕왕릉과 원성왕릉의 형식을 많이 본따고'
    ("13-37-0000300000000", "LOCATED_IN", "원성왕릉"),
    ("12-37-0005810000000", "LOCATED_IN", "축서사"),        # 경주 골굴암 마애여래좌상 — '봉화 축서사 … 와 유사한'
    ("13-37-0000070000000", "LOCATED_IN", "사천왕사"),      # 경주 망덕사지 — '황룡사, 사천왕사, 황복사와 함께 중요한 사찰'
    ("13-37-0000070000000", "LOCATED_IN", "황복사"),
    ("21-37-0006080000000", "LOCATED_IN", "보분동사지"),    # 경주 사천왕사지 당간지주 — '… 보분동사지 등에서 확인되는 형식'
    ("12-37-0006650000000", "LOCATED_IN", "능지탑"),        # 경주 낭산 마애보살삼존좌상 — '능지탑이 이곳과 가까이 있는 점'
    ("18-37-0000830000000", "LOCATED_IN", "심수정"),        # 경주 양동마을 강학당 — 이웃 건물
    ("18-37-0000830000000", "LOCATED_IN", "안락정"),        # 〃 '안락정과 함께'
    # A-2 넓은 지역 유산 → 그 안에 있는 곳(방향이 거꾸로). 바른 방향은 아래 AREA_MEMBERS로 다시 잇는다
    *[("13-37-0001610000000", "LOCATED_IN", x) for x in ("계림", "동궁과 월지", "내물왕릉", "월성", "첨성대")],                 # 경주 동부 사적지대
    *[("13-37-0005640000000", "LOCATED_IN", x) for x in ("탈해왕릉", "백률사", "동천동 고분군", "굴불사", "소금강산", "표암")],  # 경주 금강산 표암봉 일원(2022)
    *[("13-37-0001630000000", "LOCATED_IN", x) for x in ("능지탑", "사천왕사", "구황리 삼층석탑")],                             # 경주 낭산 일원
    *[("13-37-0003110000000", "LOCATED_IN", x) for x in ("남산신성", "미륵곡", "포석정")],                                       # 경주 남산 일원
    *[("23-37-0000850000000", "LOCATED_IN", x) for x in ("일성재", "귀산서사")],                                                 # 종오정일원
    # B-1 유적이 자기 자신(또는 같은 곳)에서 '출토'된 것 — 원문은 '이곳을 발굴하니 다른 유물이 나왔다'
    ("13-37-0002630000000", "EXCAVATED_FROM", "경주 동방동 와요지"),
    ("13-37-0000820000000", "EXCAVATED_FROM", "경주 천군동 사지"),
    ("13-37-0003500000000", "EXCAVATED_FROM", "구정동 고분군"),
    ("13-37-0000060000000", "EXCAVATED_FROM", "황룡사"),          # 경주 황룡사지
    ("13-37-0000150000000", "EXCAVATED_FROM", "흥륜사지"),        # 경주 흥륜사지
    ("13-37-0000180000000", "EXCAVATED_FROM", "안압지"),          # 경주 동궁과 월지
    ("23-37-0000340000000", "EXCAVATED_FROM", "능지탑"),          # 경주능지탑지
    ("12-37-0019350000000", "EXCAVATED_FROM", "남산 용장계 지곡 제3사지"),   # 지곡 제3사지 삼층석탑 — 절터에서 나온 와당 이야기
    ("21-37-0004490000000", "EXCAVATED_FROM", "지암곡 제3사지"),             # 지암곡 제3사지 삼층석탑 — 흩어진 탑재를 모아 복원
    # B-2 '출토'가 아닌 뜻을 출토로 뽑은 것
    ("12-37-0009590000000", "EXCAVATED_FROM", "봉서사"),      # 기림사 소조비로자나불 복장전적 — '합천 봉서사에서 판각 인출한'(찍어 낸 곳)
    ("21-37-0006000000000", "EXCAVATED_FROM", "운문사"),      # 대방광원각수다라요의경 — '운문사에서 간행한 판본'(펴낸 곳)
    ("16-37-0005400000000", "EXCAVATED_FROM", "신라고분"),    # 경주개 동경이 — '신라고분에서 토우로 발굴'(개 모양 토우가 나온 것, 개가 출토된 것 아님)
    # C-2 유산과 이름만 같은 장소 노드를 따로 만들어 자기에게 이은 것 — 그 장소에 이어진 다른 유산이 없어 정보가 없다
    #   (동부사적지대는 A-2로 속한 유산 5건이 생겨 남긴다)
    ("13-37-0000430000000", "REPRESENTS", "금척리 고분군"),
    ("13-37-0002190000000", "REPRESENTS", "배동 삼릉"),
    ("13-37-0003500000000", "REPRESENTS", "구정동 고분군"),
    ("23-37-0001150000000", "REPRESENTS", "손순유허"),
    # C-1 '대릉원 내에 있는 무덤' — 안에 있다는 뜻(LOCATED_IN → 대릉원은 이미 있음)을 '대표한다'로도 넣은 것
    ("13-37-0001750000000", "REPRESENTS", "대릉원"),     # 경주 미추왕릉
    # C-3 경주 불국사는 불국사 그 자체 — 아래 REPRESENTS로 바꾸므로 자기에게 '속한다'는 지운다
    ("13-37-0005020000000", "LOCATED_IN", "불국사"),
    # 장소 규칙 통일 — 분황사지는 '대표한다'가 이미 있으므로 겹치는 '속한다'를 지운다
    ("13-37-0005480000000", "LOCATED_IN", "분황사"),
    ("13-37-0000180000000", "LOCATED_IN", "안압지"),        # 경주 동궁과 월지 — 〃 ('대표한다 → 안압지'가 이미 있음)
    # 같은 이름의 장소에 자기 말고 아무것도 없는 '속한다'(C-2와 같은 경우) — 포석정지 → 남산 등 다른 장소 연결은 남는다
    ("13-37-0000150000000", "LOCATED_IN", "흥륜사지"),          # 경주 흥륜사지
    ("13-37-0000010000000", "LOCATED_IN", "포석정"),            # 경주 포석정지
    ("13-37-0001590000000", "LOCATED_IN", "이견대"),            # 경주 이견대
    ("13-37-0004760000000", "LOCATED_IN", "황성동 고분"),       # 경주 황성동 고분
    ("13-37-0004190000000", "LOCATED_IN", "용강동 원지 유적"),  # 경주 용강동 원지 유적
}
# 장소 규칙 통일 — 장소 '전체'를 지정한 유산(절터 · 서원)이 '속한다'로 뽑힌 것을 '대표한다'로 바꾼다(근거는 LLM 추출 그대로)
#   그 장소에 다른 유산(석탑 · 건물)이 속해 있어 전체 / 일부를 구별할 의미가 있는 것만
SITE_RECLASS = {
    ("13-37-0000310000000", "LOCATED_IN", "감은사"): "REPRESENTS",       # 경주 감은사지 (← 동·서 삼층석탑)
    ("13-37-0000460000000", "LOCATED_IN", "원원사"): "REPRESENTS",       # 경주 원원사지 (← 동·서 삼층석탑)
    ("13-37-0000060000000", "LOCATED_IN", "황룡사"): "REPRESENTS",       # 경주 황룡사지 (← 구층목탑 금동찰주본기)
    ("13-37-0000450000000", "LOCATED_IN", "장항리사지"): "REPRESENTS",   # 경주 장항리 사지 (← 서 오층석탑)
    ("23-37-0000880000000", "LOCATED_IN", "용산서원"): "REPRESENTS",     # 용산서원 (← 충의당)
}
# C-3 장소 자체를 지정한 유산 → 그 장소(다른 유산들이 LOCATED_IN로 속해 있는 곳). 근거는 그 유산 자신의 설명문
REPRESENTS = [
    ("18-37-0001890000000", "양동마을", "월성 손씨와 여강 이씨의 양대문벌로 이어 내려온 동족마을로"),                                    # 경주 양동마을
    ("13-37-0003110000000", "남산", "경주 남산은 금오산이라고도 하며, 신라 천년의 역사를 통해 가장 신성시 되어왔던 곳이다."),              # 경주 남산 일원
    ("13-37-0001630000000", "낭산", "누에고치모양처럼 남북으로 길게 누워 낮은 구릉을 이루는 이 산은 신라 실성왕 12년(413)부터 신성하게 여겨져 성역으로 보존되어 온 곳이다."),  # 경주 낭산 일원
    ("13-37-0005020000000", "불국사", "경주 토함산에 자리잡은 불국사는 신라 경덕왕 10년(751)에 당시 재상이었던 김대성이 짓기 시작하여, 혜공왕 10년(774)에 완성하였다."),  # 경주 불국사
    ("13-37-0005120000000", "대릉원", "경주 평야 한복판에 서로 인접해 있는 신라 시대의 고분군을 통합하여 재지정하였다."),                 # 경주 대릉원 일원
    ("13-37-0005640000000", "금강산", "금강산 표암봉 일원은 소금강산(해발 176.7m)의 정상에서 남으로 표암(기념물)과 탈해왕릉(사적)이 위치하는 곳까지"),  # 경주 금강산 표암봉 일원(2022)
    ("21-37-0001910000000", "경주향교", "경주 향교가 처음 지어진 시기는 잘 알 수 없으나, 조선 성종 23년(1492)에 서울의 성균관을 본 떠 고쳐지었다고 한다."),  # 경주향교
    ("13-37-0001540000000", "옥산서원", "이곳은 선조 5년(1572)에 경주부윤 이제민이 처음 세웠고, 그 다음해에 임금에게 ‘옥산’이라는 이름을 받아 사액서원이 되었다."),  # 경주 옥산서원
    ("12-37-0004130000000", "독락당", "독락당은 회재 이언적 선생의 제사를 받드는 옥산서원 뒤편에 있는 사랑채이다."),                       # 경주 독락당
]
MANUAL_TRIPLES += [{"id": i, "subject_kind": "이 유산", "subject": None, "relation": "REPRESENTS", "object": site,
                    "object_kind": "Site", "evidence": ev} for i, site, ev in REPRESENTS]
# D 불상 복장(배 속)에서 나온 전적 — LLM이 못 뽑은 FOUND_IN
MANUAL_TRIPLES += [{"id": "12-37-0009590000000", "subject_kind": "이 유산", "subject": None, "relation": "FOUND_IN",   # 경주 기림사 소조비로자나불 복장전적
                    "object": "경주 기림사 소조비로자나삼불좌상", "object_kind": "Heritage", "object_id": "12-37-0009580000000",
                    "evidence": "경주 기림사 소조비로자나불 복장의 전적 유물은 사경(寫經)과 목판본(木版本) 등 일괄 54건 71책이다."}]
# A-2 바른 방향: 넓은 지역 유산의 설명문이 이름을 들어 '이 안에 있다'고 한 유산 → 그 지역 장소.
#   근거는 넓은 지역 유산의 설명문에 있으므로 evidence_from(관계 속성 source_id)에 그 유산 id를 남긴다.
#   같은 연결을 LLM이 그 유산 자신의 설명문에서 이미 뽑았으면 그쪽(자기 설명문 근거)을 둔다.
AREA_MEMBERS = [
    ("13-37-0001610000000", "동부사적지대",           # 경주 동부 사적지대
     "동궁과 월지, 경주 월성, 첨성대, 계림, 내물왕릉 등 외에도 수십기에 달하는 신라 무덤이 완전한 상태로 보존되어 있다",
     ["13-37-0000190000000", "13-37-0000180000000", "13-37-0001880000000", "13-37-0000160000000", "11-37-0000310000000"]),  # 계림 · 동궁과 월지 · 내물왕릉 · 월성 · 첨성대
    ("13-37-0005640000000", "금강산",                 # 경주 금강산 표암봉 일원(2022)
     "국가지정문화유산은 경주 굴불사지 석조사면불상(보물)과 경주 탈해왕릉(사적)이 있고, 도지정문화유산은 경주 표암(기념물), 경주 동천동 마애삼존불좌상(유형문화유산), 백률사 대웅전(문화유산자료), 숭신전(문화유산자료) 등이 있다",
     ["12-37-0001210000000", "13-37-0001740000000", "23-37-0000540000000", "21-37-0001940000000", "31-37-0000040000000", "31-37-0002550000000"]),
    ("13-37-0001630000000", "낭산",                   # 경주 낭산 일원
     "신라 향가의 현장인 사천왕사지, 문무왕의 화장터로 여겨지는 능지탑",
     ["13-37-0000080000000", "23-37-0000340000000"]),                                                                         # 사천왕사지 · 능지탑지
    ("13-37-0003110000000", "남산",                   # 경주 남산 일원
     "주요 문화유산으로는 경주 남산 미륵곡 석조여래좌상(보물), 경주 포석정지(사적), 경주 남산신성(사적) 등이 있는데",
     ["12-37-0001360000000", "13-37-0000010000000", "13-37-0000220000000"]),                                                  # 미륵곡 석조여래좌상 · 포석정지 · 남산신성
]
MANUAL_TRIPLES += [{"id": m, "subject_kind": "이 유산", "subject": None, "relation": "LOCATED_IN", "object": site,
                    "object_kind": "Site", "evidence": ev, "evidence_from": area, "if_missing": True}
                   for area, site, ev, members in AREA_MEMBERS for m in members]
MENTION_RECLASS = {     # 예전 MENTIONS_PERSON 추출 가운데 새 관계로 옮기는 것 — (유산 명칭, 인물) → 관계. 나머지 MENTIONS_PERSON은 버린다
    ("최진립전적및유품", "최진립"): "BELONGED_TO",                 # '장군의 유품이다'
    ("경주 월암종택", "김호"): "RESIDENCE_OF",                  # '김호가 살았던 집이다'
    ("경주 재매정", "김유신"): "RESIDENCE_OF",                  # '김유신 장군 집에 있던 우물이다'
    ("경주 양동마을 사호당 고택", "이능승"): "RESIDENCE_OF",     # '이능승 선생이 살았던 집'
    ("경주 양동마을 이향정 고택", "이범중"): "RESIDENCE_OF",     # '이범중 선생이 살던 곳'
}
GORYEO_SAME_NAME = {"숙종", "인종", "고종", "태조", "문종", "성종", "현종", "원종", "충선왕", "공민왕"}   # 근거에 '고려 OO'면 '고려 OO'로 뗀다
REIGN_FIX = {"고종": (1863, 1907), "고려 숙종": (1095, 1105), "태종무열왕": (654, 661)}   # 설명문의 고종은 모두 조선 고종


def fix_name(kind: str, name: str, evidence: str, maps: dict) -> str | None:
    name = name.strip()
    name = MANUAL_RAW.get(kind, {}).get(name, name)
    name = maps.get(kind, {}).get(name, name)
    name = MANUAL_RAW.get(kind, {}).get(name, name)
    if name in DROP_NAMES.get(kind, set()):
        return None
    if kind == "Person" and name in GORYEO_SAME_NAME and f"고려 {name}" in evidence:
        name = f"고려 {name}"
    return name


# ---------------------------------------------------------------------
# 4. 그래프에 붙이기
# ---------------------------------------------------------------------
def heritage_resolver():
    norm = lambda s: squash(s).replace("경주", "")
    by_norm = {norm(h["ccbaMnm1"]): h["id"] for h in heritage}

    def resolve(name: str, self_id: str):
        n = norm(name)
        # 이름이 가장 비슷한 유산 하나(유사도 0.75 이상) — '감은사지 서 삼층석탑' → '경주 감은사지 동·서 삼층석탑'
        # 가장 비슷한 것이 자기 자신이면 버린다(이 유산 '안에서' 발견된 것을 거꾸로 뽑은 경우)
        best = difflib.get_close_matches(n, list(by_norm), n=1, cutoff=0.75)
        if not best or by_norm[best[0]] == self_id:
            return None
        return by_norm[best[0]]
    return resolve


def attach(raw: list[dict]):
    kept = [{**t, "id": r["id"], "heritage": r["name"]} for r in raw for t in r["triples"] if not t["drop"]]
    if NAMES_PATH.exists() and "--recanon" not in sys.argv:
        maps = json.loads(NAMES_PATH.read_text(encoding="utf-8"))
        print("이름 통일: 저장된 결과 사용 →", NAMES_PATH.name)
    else:
        maps = canonical_maps(kept)
        NAMES_PATH.write_text(json.dumps(maps, ensure_ascii=False, indent=1), encoding="utf-8")
    for kind in maps:     # 수동 보정과 어긋나는 LLM 묶음은 버린다(예: 익재→이언적, 문중끼리 묶음)
        maps[kind] = {a: c for a, c in maps[kind].items()
                      if a not in MANUAL_RAW.get(kind, {}) and c not in DROP_NAMES.get(kind, set()) and a not in DROP_NAMES.get(kind, set())}
    resolve = heritage_resolver()

    final, unresolved, dropped_names = [], [], 0
    for t in kept:
        t = dict(t)
        t["relation"] = OLD_NAMES.get(t["relation"], t["relation"])    # 저장된 추출 결과의 예전 이름 → TTL 이름
        if t["object_kind"] == "Heritage":
            target = resolve(t["object"], t["id"])
            if not target:
                unresolved.append((t["heritage"], t["object"]))
                continue
            t["object_id"] = target
        else:
            t["object"] = fix_name(t["object_kind"], t["object"], t["evidence"], maps)
            if t["object"] is None:
                dropped_names += 1
                continue
        if t["subject_kind"] in ("인물", "장소"):
            t["subject"] = fix_name({"인물": "Person", "장소": "Site"}[t["subject_kind"]], t["subject"], t["evidence"], maps)
            if t["subject"] is None:
                dropped_names += 1
                continue
        if t["relation"] == "MENTIONS_PERSON":
            new_rel = MENTION_RECLASS.get((t["heritage"], t["object"]))
            if not new_rel:
                continue
            t["relation"] = new_rel
            t.pop("role", None)
        if t["relation"] not in RELATIONS:            # TTL에서 뺀 관계(ORIGINALLY_AT · MOVED_TO · DAMAGED_DURING)
            continue
        if (t["id"], t["relation"], t["object"]) in DROP_TRIPLES:
            continue
        t["relation"] = SITE_RECLASS.get((t["id"], t["relation"], t["object"]), t["relation"])
        final.append(t)
    print(f"수동 보정으로 버린 트리플(인물·사건 아님) {dropped_names}개")
    print("관계별 트리플:", dict(Counter(t["relation"] for t in final)))

    # 같은 (유산, 인물) 쌍에 FOUNDED_BY·COMPLETED_BY가 있으면 DURING_REIGN_OF를 뺀다
    pair_rels = defaultdict(set)
    for t in final:
        if t["subject_kind"] == "이 유산" and t["object_kind"] == "Person":
            pair_rels[(t["id"], t["object"])].add(t["relation"])
    def redundant(t):
        if t["subject_kind"] != "이 유산" or t["object_kind"] != "Person":
            return False
        rels = pair_rels[(t["id"], t["object"])]
        if t["relation"] == "DURING_REIGN_OF":
            return bool(rels & {"FOUNDED_BY", "COMPLETED_BY"})
        return False
    n0 = len(final)
    final = [t for t in final if not redundant(t)]
    print(f"중복 관계 정리 {n0 - len(final)}개")

    # 같은 (주어, 관계, 대상)은 하나로 — 근거는 처음 것
    seen, dedup = set(), []
    for t in final:
        key = (t["subject_kind"], t["subject"] if t["subject_kind"] != "이 유산" else t["id"], t["relation"],
               t.get("object_id") or t["object"])
        if key not in seen:
            seen.add(key)
            dedup.append(t)
    final = dedup
    if unresolved:
        print(f"FOUND_IN 대상 유산을 못 찾아 버림 {len(unresolved)}개: {unresolved[:8]}")

    for m in MANUAL_TRIPLES:
        h = HERITAGE[m["id"]]
        why = check(HERITAGE[m.get("evidence_from", m["id"])], {**m, "evidence": m["evidence"]})
        if why:
            raise ValueError(f"수동 트리플 검증 실패 {h['ccbaMnm1']} {m['relation']} {m['object']}: {why}")
        key = (m["subject_kind"], m["subject"] if m["subject_kind"] != "이 유산" else m["id"], m["relation"], m["object"])
        if key in seen and m.get("if_missing"):     # 자기 설명문에서 이미 뽑힌 연결이면 그대로 둔다
            continue
        if key in seen:     # 같은 것을 LLM도 뽑았으면 사람이 확인한 것으로 바꾼다(예: 김호 역할 '공을 세움' → '의병장')
            final = [t for t in final if (t["subject_kind"], t["subject"] if t["subject_kind"] != "이 유산" else t["id"],
                                          t["relation"], t.get("object_id") or t["object"]) != key]
        seen.add(key)
        final.append({**m, "heritage": h["ccbaMnm1"], "source": "manual"})
    print(f"수동 트리플 {len(MANUAL_TRIPLES)}개 검증·추가")

    persons = sorted({t["object"] for t in final if t["object_kind"] == "Person"} |
                     {t["subject"] for t in final if t["subject_kind"] == "인물"})
    REIGNS_PATH = OUT / "reigns.json"     # 재위 연도(LLM 일반 지식) — 한 번 만든 뒤 재사용, 새 인물만 묻는다
    cached = json.loads(REIGNS_PATH.read_text(encoding="utf-8")) if REIGNS_PATH.exists() else {"asked": [], "kings": {}}
    new = [n for n in persons if n not in cached["asked"]]
    if new:
        for k in reign_chain.invoke({"names": "\n".join(new)}).kings:
            if k.name in new:
                cached["kings"][k.name] = [k.reignStart, k.reignEnd]
        cached["asked"] = sorted(set(cached["asked"]) | set(new))
        REIGNS_PATH.write_text(json.dumps(cached, ensure_ascii=False, indent=1), encoding="utf-8")
    reigns = {n: Reign(name=n, reignStart=v[0], reignEnd=v[1]) for n, v in cached["kings"].items() if n in persons}
    for n, (st, en) in REIGN_FIX.items():
        if n in persons:
            reigns[n] = Reign(name=n, reignStart=st, reignEnd=en)
    print(f"인물 {len(persons)}명 중 왕(재위 연도) {len(reigns)}명")

    aliases = defaultdict(set)
    for kind, m in list(maps.items()) + list(MANUAL_RAW.items()):
        for a, c in m.items():
            c = MANUAL_RAW.get(kind, {}).get(c, c)
            if a != c:
                aliases[(kind, c)].add(a)

    FINAL_PATH.write_text(json.dumps(final, ensure_ascii=False, indent=1), encoding="utf-8")

    driver = GraphDatabase.driver(os.environ.get("GYEONGJU_NEO4J_URI", "bolt://localhost:7688"),
                                  auth=("neo4j", os.environ["NEO4J_PASSWORD"]))
    run = lambda c, **p: driver.execute_query(c, **p)[0]
    for label in ("Person", "Site", "Event"):
        run(f"CREATE CONSTRAINT mp_{label.lower()}_name IF NOT EXISTS FOR (n:{label}) REQUIRE n.name IS UNIQUE")

    # 다시 붙일 때 같은 결과가 되도록 — 설명문에서 붙인 관계(예전 이름 포함)와 Person·Site·Event 노드를 먼저 지운다
    text_rels = sorted(set(RELATIONS) | set(OLD_NAMES) | {"POSTHUMOUS_CONTEXT", "MENTIONS_PERSON"})
    run("MATCH (:MP)-[r]->(:MP) WHERE type(r) IN $rels DELETE r", rels=text_rels)
    run("MATCH (n:MP) WHERE n:Person OR n:Site OR n:Event DETACH DELETE n")

    nodes = []
    for t in final:
        if t["object_kind"] in ("Person", "Site", "Event"):
            nodes.append((t["object_kind"], t["object"]))
        if t["subject_kind"] == "인물":
            nodes.append(("Person", t["subject"]))
        if t["subject_kind"] == "장소":
            nodes.append(("Site", t["subject"]))
    for label in ("Person", "Site", "Event"):
        rows = [{"name": n, "aliases": sorted(aliases.get((label, n), [])),
                 "reignStart": reigns[n].reignStart if label == "Person" and n in reigns else None,
                 "reignEnd": reigns[n].reignEnd if label == "Person" and n in reigns else None}
                for n in sorted({n for l, n in nodes if l == label})]
        run(f"""UNWIND $rows AS r MERGE (x:{label}:MP {{name: r.name}})
                SET x.aliases = r.aliases, x.reignStart = r.reignStart, x.reignEnd = r.reignEnd""", rows=rows)   # 재위 연도는 LLM 일반 지식(TTL 설명에 적음)

    props = ("role", "kind", "year", "area", "findspot_raw", "part")    # 근거 문장(evidence)은 JSON에만 두고 그래프에는 청크 id(evidenceid)를 넣는다
    by_shape = defaultdict(list)
    for t in final:
        p = {k: t[k] for k in props if t.get(k) not in (None, "")}
        ev = re.sub(r"\s+", "", t["evidence"])
        hit = [c["chunk_id"] for c in CHUNKS[t.get("evidence_from") or t["id"]] if ev in re.sub(r"\s+", "", c["text"])]
        if hit:
            p["evidenceid"] = hit[0]
        if "findspot_raw" in p:
            p["findspotRaw"] = p.pop("findspot_raw")
        if t["relation"] == "PARTICIPATED_IN":
            p["source_id"] = t["id"]
        elif t.get("evidence_from"):      # 근거가 다른 유산의 설명문에 있는 연결 — 그 유산 id
            p["source_id"] = t["evidence_from"]
        row = {"id": t["id"], "subject": t.get("subject"), "object": t["object"], "object_id": t.get("object_id"), "props": p}
        start = {"이 유산": "h", "인물": "p", "장소": "s"}[t["subject_kind"]]
        by_shape[(start, t["relation"], t["object_kind"])].append(row)

    START = {"h": "MATCH (a:Heritage:MP {id: r.id})",
             "p": "MATCH (a:Person:MP {name: r.subject})",
             "s": "MATCH (a:Site:MP {name: r.subject})"}
    for (start, rel, okind), rows in by_shape.items():
        end = "MATCH (b:Heritage:MP {id: r.object_id})" if okind == "Heritage" else f"MATCH (b:{okind}:MP {{name: r.object}})"
        run(f"UNWIND $rows AS r {START[start]} {end} CREATE (a)-[x:{rel}]->(b) SET x = r.props", rows=rows)

    print("\n[노드]")
    for r in run("MATCH (n:MP) WITH [l IN labels(n) WHERE l <> 'MP'][0] AS l RETURN l, count(*) AS c ORDER BY c DESC"):
        print(f"  {r['l']:<14}{r['c']}")
    print("[관계 — 설명문에서 붙인 것(LLM 추출 + 수동)]")
    for r in run("""MATCH (a:MP)-[x]->(b:MP) WHERE type(x) IN $rels
                    RETURN [l IN labels(a) WHERE l <> 'MP'][0] AS s, type(x) AS t, [l IN labels(b) WHERE l <> 'MP'][0] AS d,
                           count(*) AS c ORDER BY c DESC""", rels=list(RELATIONS)):
        print(f"  ({r['s']})-[{r['t']}]->({r['d']})  {r['c']}")
    print("저장 →", FINAL_PATH)
    driver.close()


if __name__ == "__main__":
    args = sys.argv[1:]
    if "--attach-only" in args:
        attach(json.loads(RAW_PATH.read_text(encoding="utf-8")))
    elif "--test" in args:
        extract(None, test=True)
    elif "--limit" in args:
        extract(int(args[args.index("--limit") + 1]))
    else:
        attach(extract(None))
