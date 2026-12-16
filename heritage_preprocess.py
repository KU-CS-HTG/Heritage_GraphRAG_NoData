"""heritage_raw.json(경주 문화유산) → 지식그래프 적재용 CSV 전처리 — v1 (역량 질문 5개 기준)

강의 05 방식대로 역량 질문(CQ)에서 출발해, CQ에 필요한 값만 뽑는다.
  CQ1 임진왜란·정유재란 때 경주에서 의병으로 활동한 인물을 조명하는 특별전을 연다. 관련 유산은?
        → 유산 · 사건(임진왜란/정유재란) · 인물 · 유산-사건 역할(의병 / 순절·전사 / 참전·공훈) · 유산-인물 역할(의병)
  CQ2 천마총·금관총에서 출토된 유물 중 국립경주박물관이 관리하는 유산을 출토지별·유형별로 분류
        → 출토지(Site) · 유산-출토지 · 유형(Type) · 관리기관(Organization)
  CQ3 통일신라 시대 모든 문화유산을 종목별로 분류했을 때 종목별 문화유산 개수는 각각 몇 개인가?
        → 시대 묶음(Era 6개) · 종목(Kind) · 묶은 근거(era_basis, 롤백용) · 시대 원문(Heritage.era_raw)
  CQ4 문무왕이 건립을 시작하고 신문왕이 완성한 사찰은? 그 석탑에서 발견된 유물과 관리기관은?
        → 인물-유산 역할(건립 시작 / 완성) · 사찰(Site) · 유산 간 언급(석탑 → 사리장엄구) · 관리기관
  CQ5 선덕여왕 특별전: 재위기의 사건·업적 유산을 고르고, 각 유산이 선덕여왕과 어떻게 이어지는지 설명
        → 인물-유산 역할(건립·창건 / 사건 / 유언 / 능묘 / 기록·문화 / 언급) · 근거 문장

공통 질문(C01 불교 유산, C02 소유·관리, C03 직선거리 500m)을 위해 더한 것: 소유자(ccbaPoss → 관리기관과 같은 Organization, OWNED_BY) ·
  좌표(longitude·latitude → Heritage.longitude·latitude) · 분류 2·3단(bcodeName·mcodeName → Heritage.bcode_name·mcode_name, 원본 그대로).
뺀 것: 한자 명칭(ccbaMnm2) · 시도/시군구 · 소재지 · 수량 · 지정일 · 등록일시 · 지정 해제 · 이미지 —
  위 질문 어디에도 쓰이지 않는다.
'추정'이 붙은 칸(_est)·표(heritage_person · heritage_event · heritage_site …)은 규칙으로 뽑은 값이라 틀릴 수 있다.
인물·사건은 사전(PERSONS · EVENTS)에 적은 것만 찾는다 — 사전에 없는 인물은 노드가 되지 않는다.

강의 노트북에서 가져온 패턴 (sif_preprocess.py와 같다)
- 08 셀 44·46 : pandas DataFrame으로 표를 만들고 to_rows()로 NaN→None 사전 리스트로 바꾼다
- 09 셀 41    : 번호를 자릿수 채워 ID로 만든다(f"P{i:03d}")
- 07 셀 13·08 : 노드마다 고유 키 칸 하나 → Neo4j 고유 제약 + MERGE 대상

실행:  python heritage_preprocess.py <heritage_raw.json> [출력폴더] [--no-infer-era]
        (--no-infer-era: 연대만 보고 시대를 정한 유산(ERA_INFERRED)을 시대에 묶지 않는다 = 롤백)
        (설명문 조각·임베딩(heritage_chunks.json·heritage_emb.npy)은 그래프에 적재하지 않는다 — 그래프 밖에서 검색하고 heritage_id로만 잇는다)
"""
import json
import re
import sys
import unicodedata
from pathlib import Path

import pandas as pd


# ── 공통 도우미 ─────────────────────────────────────────────
def clean(s) -> str | None:
    """NFKC 정규화 + 공백 하나로 접기. 빈 값은 None."""
    if s is None:
        return None
    s = unicodedata.normalize("NFKC", str(s))
    s = re.sub(r"\s+", " ", s).strip()
    return s or None


def raw_strip(s) -> str | None:
    """CQ3용 — 앞뒤 공백만 떼고 글자는 그대로 둔다(NFKC·공백 접기 없음). 빈 값은 None."""
    if s is None:
        return None
    s = str(s).strip()
    return s or None


def to_rows(df: pd.DataFrame) -> list[dict]:            # 08 셀 46 그대로
    clean_df = df.astype(object).where(df.notna(), None)
    return clean_df.to_dict("records")


def to_coord(v) -> float | None:
    """위·경도 문자열 → 실수. 비었거나 0이거나 숫자가 아니면 None."""
    try:
        f = float(str(v).strip())
    except (TypeError, ValueError):
        return None
    return f if f else None


def squash(s: str) -> str:
    """이름 맞대기용 — 한글·영숫자만 남긴다('동·서'와 '동ㆍ서', 띄어쓰기 차이를 없앤다)."""
    return re.sub(r"[^0-9A-Za-z가-힣]", "", unicodedata.normalize("NFKC", s))


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\s*\n\s*", text) if s.strip()]


def split_clauses(sentence: str) -> list[str]:
    return [c.strip() for c in re.split(r"[,，;]", sentence) if c.strip()]


# ── 사전: 인물 · 사건 ───────────────────────────────────────
# {대표 이름: (유형, [찾을 표기])}  — CQ1·CQ4·CQ5에 나오는 인물 + 신라 왕.
# 짧아서 다른 낱말에 섞이는 이름(의상·자장가 등)은 일부러 넣지 않았다. '선덕왕'(37대)은 '선덕여왕'과 다른 왕이라 넣지 않는다.
KINGS = ["혁거세", "남해왕", "유리왕", "탈해왕", "파사왕", "지마왕", "일성왕", "아달라왕", "벌휴왕", "내해왕", "조분왕",
         "첨해왕", "미추왕", "유례왕", "기림왕", "흘해왕", "내물왕", "실성왕", "눌지왕", "자비왕", "소지왕", "지증왕",
         "법흥왕", "진흥왕", "진지왕", "진평왕", "선덕여왕", "진덕여왕", "태종무열왕", "문무왕", "신문왕", "효소왕",
         "성덕왕", "효성왕", "경덕왕", "혜공왕", "원성왕", "소성왕", "애장왕", "헌덕왕", "흥덕왕", "희강왕", "민애왕",
         "신무왕", "문성왕", "헌안왕", "경문왕", "헌강왕", "정강왕", "진성여왕", "효공왕", "신덕왕", "경명왕", "경애왕",
         "경순왕"]
ALIASES = {"혁거세": ["박혁거세", "혁거세"], "탈해왕": ["탈해왕", "석탈해", "탈해"],
           "태종무열왕": ["태종무열왕", "무열왕"], "문무왕": ["문무왕", "문무대왕"]}
PERSONS: dict[str, tuple[str, list[str]]] = {k: ("왕", ALIASES.get(k, [k])) for k in KINGS}
PERSONS.update({
    "김유신": ("장군·신하", ["김유신"]),
    "김양도": ("장군·신하", ["김양도"]),
    "비담": ("장군·신하", ["비담"]),
    "원효": ("승려", ["원효"]),
    "자장": ("승려", ["자장"]),
    "아비지": ("장인", ["아비지"]),
    "김호": ("의병·무신", ["김호"]),
    "최진립": ("의병·무신", ["최진립"]),
    "최계종": ("의병·무신", ["최계종", "계종"]),
    "최봉천": ("의병·무신", ["최봉천"]),
    "이방린": ("의병·무신", ["이방린"]),
    "권복흥": ("의병·무신", ["권복흥"]),
    "김석견": ("의병·무신", ["김석견"]),
    "이희룡": ("의병·무신", ["이희룡"]),
    "권응수": ("의병·무신", ["권응수"]),
    "박의장": ("의병·무신", ["박의장"]),
    "손종로": ("의병·무신", ["손종로"]),
})
PERSON_ID = {name: f"P{i:03d}" for i, name in enumerate(PERSONS, start=1)}       # 09 셀 41 방식
PERSON_RX = {name: re.compile("|".join(map(re.escape, al))) for name, (_, al) in PERSONS.items()}

EVENTS = {"임진왜란": ["임진왜란"], "정유재란": ["정유재란"], "병자호란": ["병자호란"]}
EVENT_ID = {name: f"V{i:02d}" for i, name in enumerate(EVENTS, start=1)}
EVENT_RX = {name: re.compile("|".join(al)) for name, al in EVENTS.items()}


# ── CQ4·CQ5 — 인물과 유산의 관계(역할) ───────────────────────
# 절·문장 속 낱말로 정하는 추정값. 한 사람이 한 유산에서 역할을 여러 개 가질 수 있다.
NEGATED = re.compile(r"(?:보지|하지|짓지|이루지)\s*못|않[았고는]")        # "완성되는 것을 보지 못하고" → 역할 아님
ROLE_RULES = [                                      # 위에서부터 처음 맞는 하나 — 앞일수록 구체적이다
    ("유언", re.compile(r"유언|묻어\s*달라|장사지낼 것")),
    ("완성", re.compile(r"완성|완공|마무리|준공|낙성")),
    ("건립·창건", re.compile(r"건립|창건|세웠|세운|세워|지었|짓게|터를 잡|발원|쌓았|쌓은|조성")),
    ("사건", re.compile(r"반란|침입|침략|공격|전투|평정|출병|토벌")),
    ("능묘", re.compile(r"무덤|왕릉|능을|능이|능은|릉")),
    ("기록·문화", re.compile(r"서동요|풍요|이두|향가|기록")),
]
START_ROLE = "건립·창건"           # CQ4는 '건립 시작'을 이 역할로 읽는다(문무왕: 건립·창건, 신문왕: 완성)

# 세부 역할(role_est)을 큰 3분류(role_type)로 묶는다 — 세부 역할은 그대로 두어 '건립 시작(건립·창건)'과 '완성'을 구분할 수 있다(Q4).
#   build   : 건립·창건·완성  — 인물이 짓거나 세우거나 완성한 유산
#   tomb    : 유언·능묘      — 인물의 무덤·유언과 관련된 유산
#   mention : 그 밖(사건·기록·문화·언급) — 이름이 나오지만 짓거나 묻힌 관계는 아님
ROLE_TYPE = {"건립·창건": "build", "완성": "build", "유언": "tomb", "능묘": "tomb",
             "사건": "mention", "기록·문화": "mention", "언급": "mention"}

# 재위기(왕이 다스린 해). build 역할이 이 기간에 일어난 일인지 판정하는 데 쓴다 — 여기에 적은 왕만 판정한다(없으면 in_reign은 비움).
REIGNS = {"선덕여왕": (632, 647)}
_YEAR = re.compile(r"(?<!\d)(\d{3,4})(?!\d)")
_REIGN_RANGE = re.compile(r"재위\s*\d{3,4}\s*[∼~\-–]\s*\d{3,4}")       # '재위 632∼647'은 재위 기간 설명이라 건립 연도가 아니다


def in_reign(person: str, clause: str, sentence: str) -> bool | None:
    """build 역할이 인물의 재위기에 일어난 일인가. True / False / None(재위기를 모르거나 시기 정보가 없음).
    절 → 문장 순으로 본다. ① 연도(예: 634, (643))가 있으면 재위기 안인지 ② '○○왕 N년'이면 즉위 N년째 ③ '○○왕 때'면 재위기."""
    if person not in REIGNS:
        return None
    start, end = REIGNS[person]
    alias = "|".join(map(re.escape, PERSONS[person][1]))
    for text in (clause, sentence):
        t = _REIGN_RANGE.sub("", text)
        years = [int(y) for y in _YEAR.findall(t)]
        for n in re.findall(rf"(?:{alias})\s*(\d{{1,2}})년", t):               # '선덕여왕 3년' → 634
            years.append(start + int(n) - 1)
        if years:
            return any(start <= y <= end for y in years)
        if re.search(rf"(?:{alias})(?:\s*\([^)]*\))?\s*(?:때|재위)", text):    # '선덕여왕(재위 632∼647) 때'
            return True
    return None


def mention_roles(text: str, name: str, rx: re.Pattern, person: str | None = None) -> list[tuple[str, str, bool | None]]:
    """유산 한 건에서 한 인물의 (역할, 근거 문장, 재위기 여부) 목록. 이름에 인물이 있으면 '능묘'(왕릉 등)·'언급'을 더한다.
    재위기 여부(in_reign)는 build 역할(건립·창건·완성)에만 의미가 있다 — 같은 역할이 여러 번 나오면 재위기인 쪽을 남긴다."""
    found: dict[str, tuple[str, bool | None]] = {}
    for sent in split_sentences(text):
        if not rx.search(sent):
            continue
        n_persons = sum(1 for r in PERSON_RX.values() if r.search(sent))
        for clause in split_clauses(sent):
            if not rx.search(clause):
                continue
            hit = next((role for role, r in ROLE_RULES if (m := r.search(clause)) and not NEGATED.search(clause[m.end():m.end() + 12])), None)
            if hit is None and n_persons == 1:           # 절에 동사가 없고 문장에 인물이 한 명뿐이면 문장 전체로 본다
                hit = next((role for role, r in ROLE_RULES if (m := r.search(sent)) and not NEGATED.search(sent[m.end():m.end() + 12])), None)
            role = hit or "언급"
            reign = in_reign(person, clause, sent) if person and ROLE_TYPE[role] == "build" else None
            old = found.get(role)
            if old is None or (reign is True and old[1] is not True):
                found[role] = (sent[:200], reign)
    if rx.search(name):
        found.setdefault("능묘" if re.search(r"릉|묘", name) else "언급", (name, None))
    if len(found) > 1:
        found.pop("언급", None)                          # 구체적 역할이 있으면 '언급'은 지운다
    return [(role, evid, reign) for role, (evid, reign) in found.items()]


# ── CQ1 — 인물과 사건의 관계 ──────────────────────────────
UIBYEONG = re.compile(r"의병")
MARTYR = re.compile(r"순절|순국|전사")
# 우선순위: 의병 > 순절·전사 > 참전·공훈. 같은 문장에 인물과 사건이 함께 나올 때만 이어 준다
# (원본에는 '인물이 사건에 참여했다'를 나타내는 칸이 없어 문장 안 함께 나옴으로 만든다).
# 결과는 '유산-사건' 관계(RELATED_EVENT {role_est, evidence})가 된다 — 인물-사건만 이으면 최진립이 스치듯 나온
# 다른 유산까지 딸려 오므로, 같은 문장에 인물과 사건이 함께 나온 유산만 사건과 잇는다. 같은 유산·사건에 여러 인물이
# 있으면 역할 우선순위가 높은 한 줄만 남긴다.
PRIORITY = {"의병": 0, "순절·전사": 1, "참전·공훈": 2}


def person_event_pairs(text: str) -> dict[tuple[str, str], tuple[str, str]]:
    pairs: dict[tuple[str, str], tuple[str, str]] = {}
    sents = split_sentences(text)
    for i, sent in enumerate(sents):
        evs = [e for e, r in EVENT_RX.items() if r.search(sent)]
        if not evs:
            continue
        # 사건이 나온 문장과 바로 다음 문장까지 본다('…임진왜란 때. 그는 의병을 일으켜…')
        window = sent + " " + (sents[i + 1] if i + 1 < len(sents) else "")
        for p, r in PERSON_RX.items():
            if PERSONS[p][0] != "의병·무신" or not r.search(sent):
                continue
            role = "의병" if UIBYEONG.search(sent) else "순절·전사" if MARTYR.search(sent) else "참전·공훈"
            if role == "참전·공훈" and UIBYEONG.search(window):
                role = "의병"
            for e in evs:
                old = pairs.get((p, e))
                if old is None or PRIORITY[role] < PRIORITY[old[0]]:
                    pairs[(p, e)] = (role, sent[:200])
    return pairs


# ── CQ2·CQ4 — 출토지·사찰(Site) ────────────────────────────
# 이름에서 '…총'(무덤)·'…사지'·'…사'로 끝나는 낱말을 찾아 한 유적으로 묶는다. '감은사지'와 '감은사'는 같은 곳 '감은사'.
SITE_TOKEN = re.compile(r"^([가-힣]{2,}?)(총|사지|사)$")
EXCAVATE_TOKEN = re.compile(r"([가-힣]{2,}총)(?:에서|내부|안|에)")           # 이름에 없고 본문에만 '○○총에서 출토'로 나올 때


NOT_SITE = re.compile(r"(?:정사|서사|삼안총)$")       # 이름 끝이 '사'·'총'이어도 사찰·무덤이 아닌 것(덕봉정사·북산서사 = 서당, 삼안총 = 무기)


def sites_from_name(name: str) -> list[tuple[str, str]]:
    toks = [t for t in re.split(r"\s+", re.sub(r"^경주\s*", "", name)) if t]
    out = []
    for t in toks:
        m = SITE_TOKEN.match(t)
        if m and not NOT_SITE.search(t):
            out.append((m.group(1) + ("총" if m.group(2) == "총" else "사"), t))
    return out[:1]                                  # 이름 하나에 유적 하나(맨 앞 낱말)


# Q2 — '미추왕릉 지구'처럼 무덤 떼를 묶는 지구. 설명문에 '○○왕릉 지구'가 나오면 그 지구도 출토지로 더한다(이름에 '…총'이 있어도 함께).
DISTRICT = re.compile(r"([가-힣]{2,}왕릉)\s*지구")
# 설명문이 '미추왕릉 지구에 있는 …무덤인 황남대총'이라고 밝힌 상위 유적 — 같은 무덤(황남대총)의 다른 유물이 지구를 적지 않았어도 지구에 넣는다.
SITE_PARENT = {"황남대총": "미추왕릉 지구"}


def sites_from_district(text: str) -> list[str]:
    return list(dict.fromkeys(m.group(1) + " 지구" for m in DISTRICT.finditer(text)))


def sites_from_text(text: str) -> list[str]:
    found = []
    for sent in split_sentences(text):
        if re.search(r"출토|발견|부장", sent):
            found += EXCAVATE_TOKEN.findall(sent)
    return list(dict.fromkeys(found))


# ── CQ3 — 시대 묶음(Era 6개) ────────────────────────────────
# 원문(ccceName)은 116종이라 Heritage.era_raw에 그대로 두고, 같은 시대끼리 묶는 Era 노드는 6개만 둔다.
# 묶은 근거는 Heritage.era_basis에 남긴다 — '원문'(원문에 시대 이름이 있다) / '연대 추정'(연대·세기만 있어 사람이 정했다).
# '통일신라 포함' 같은 원문 조건 질문은 era_raw로, 시대 단위 질문은 Era로 푼다.
ERA_NODES = ["삼국시대", "신라시대", "통일신라시대", "고려시대", "조선시대", "근대"]
ERA_ID = {name: f"E{i:02d}" for i, name in enumerate(ERA_NODES, start=1)}


def era_from_text(raw: str | None) -> str | None:
    """원문에 시대 이름이 있으면 그 시대. 위에서부터 처음 맞는 규칙 — '통일신라'를 '신라'보다 먼저 본다."""
    if not raw:
        return None
    if "통일신라" in raw:
        return "통일신라시대"
    if "삼국" in raw and "신라" not in raw.replace("삼국(신라)", ""):
        return "삼국시대"
    if "신라" in raw:
        return "신라시대"
    if "조선" in raw:                       # '고려시대 ∼ 조선후기'처럼 두 시대에 걸친 값은 조선으로 간다
        return "조선시대"
    if "고려" in raw:
        return "고려시대"
    if "근대" in raw:
        return "근대"
    return None


# ▼▼▼ 롤백 대상 — 연대·세기만 적혀 있어 사람이 시대를 정한 것(era_basis = '연대 추정') ▼▼▼
# {no: (시대, 근거)}.  이 표를 비우거나 `--no-infer-era`로 돌리면 이 유산들은 Era 관계가 없어지고 era_raw만 남는다.
ERA_INFERRED: dict[str, tuple[str, str]] = {
    # 세기·연대만 적힌 것 (9건)
    "2474":  ("통일신라시대", "7세기 말 — 통일(676) 이후"),
    "3313":  ("통일신라시대", "7c후반~8c전반"),
    "3318":  ("신라시대",     "3c말~4c초 — 통일 이전 신라"),
    "3327":  ("신라시대",     "7세기 중반 — 통일(676) 이전으로 봄(경계라 애매)"),
    "3325":  ("통일신라시대", "경덕왕 19년(760)"),
    "2271":  ("조선시대",     "16~17세기"),
    "2472":  ("조선시대",     "1509~1614년"),
    "2473":  ("조선시대",     "15~17세기 — 15세기는 조선 초(1392~)"),
    "17345": ("조선시대",     "1573년(선조 6)"),
    # 연도가 여러 개 적힌 조선 시기 기록물·불상 (3건)
    "19746": ("조선시대",     "구안 1523년(중종 18), 신안 1741년(영조 17)"),
    "19747": ("조선시대",     "당하제명기 1426년(세종 8), 도선생안 1622년(광해군 14)"),
    "20619": ("조선시대",     "1609년(광해군 1) 조성, 1775년(영조 51) 개금보수"),
}
# 위 12건과 별도 — 근대 노드를 채우는 연도만 적힌 3건(근대 노드를 안 쓰면 이 표도 비운다)
ERA_INFERRED_EXTRA: dict[str, tuple[str, str]] = {
    "22232": ("근대", "1930년대"),
    "15226": ("근대", "1932년경"),
    "15228": ("근대", "1919년"),
}
# ▲▲▲ 롤백 대상 끝 ▲▲▲


def era_of(no: str, raw: str | None, infer: bool) -> tuple[str | None, str | None]:
    """(시대 노드 이름, 근거) — 근거는 '원문' · '연대 추정' · None(묶지 않음)."""
    e = era_from_text(raw)
    if e:
        return e, "원문"
    if infer and no in {**ERA_INFERRED, **ERA_INFERRED_EXTRA}:
        return {**ERA_INFERRED, **ERA_INFERRED_EXTRA}[no][0], "연대 추정"
    return None, None


# ── 실행 ─────────────────────────────────────────────────
def main(src: str, out_dir: str, infer_era: bool = True) -> None:
    raw = json.loads(Path(src).read_text(encoding="utf-8"))
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    kinds: dict[str, dict] = {}
    types: dict[tuple, dict] = {}
    orgs: dict[str, dict] = {}
    sites: dict[str, dict] = {}
    heritages = []
    h_site, h_person, h_event, h_ref, h_owner, h_event_person = [], [], [], [], [], []

    for rec in raw:
        hid = rec["id"]                                  # 청크·임베딩의 heritage_id와 같은 값 — 벡터 검색과 그대로 잇는다
        name = clean(rec["ccbaMnm1"])
        text = clean_text = "\n".join(l.strip() for l in str(rec.get("content") or "").splitlines() if l.strip())

        kind = clean(rec["ccmaName"])
        kinds.setdefault(kind, {"kind_name": kind})

        g, b, s = clean(rec.get("gcodeName")), clean(rec.get("bcodeName")), clean(rec.get("scodeName"))
        tkey = (g, s or b or g)               # 유형 = 1단 + (4단 없으면 2단) 이름 — 같은 이름이면 한 노드
        if tkey not in types:
            types[tkey] = {"type_id": f"T{len(types) + 1:03d}", "type_name": s or b or g, "gcode_name": g}

        admin = clean(rec["ccbaAdmin"])
        orgs.setdefault(admin, {"org_id": f"O{len(orgs) + 1:03d}", "org_name": admin})
        owner = clean(rec.get("ccbaPoss"))               # 소유자 — 관리기관과 같은 이름이면 같은 Organization 노드
        if owner:
            orgs.setdefault(owner, {"org_id": f"O{len(orgs) + 1:03d}", "org_name": owner})
            h_owner.append({"heritage_id": hid, "org_id": orgs[owner]["org_id"]})

        era_raw = raw_strip(rec.get("ccceName"))         # CQ3 — 원문은 한 글자도 고치지 않고 값으로 둔다
        era_name, era_basis = era_of(str(rec["no"]), era_raw, infer_era)

        heritages.append({"heritage_id": hid, "no": rec["no"], "name": name, "kind_name": kind,
                          "type_id": types[tkey]["type_id"],
                          "org_id": orgs[admin]["org_id"], "era_id": ERA_ID[era_name] if era_name else None,
                          "era_raw": era_raw, "era_basis": era_basis, "overview": text,
                          "latitude": to_coord(rec.get("latitude")), "longitude": to_coord(rec.get("longitude")),
                          "bcode_name": b, "mcode_name": clean(rec.get("mcodeName"))})

        # 유적 — 이름 → 본문 순
        found = [(k, "이름") for k, _ in sites_from_name(name)] or [(k, "본문 출토") for k in sites_from_text(text)]
        found += [(k, "본문 지구") for k in sites_from_district(text)]
        found += [(SITE_PARENT[k], "상위 유적") for k, _ in list(found) if k in SITE_PARENT]
        site_rule: dict[str, str] = {}
        for k, r in found:
            site_rule.setdefault(k, r)                       # 같은 유적이 두 규칙에 걸리면 먼저 걸린 규칙을 남긴다
        for site_name, rule in site_rule.items():
            sites.setdefault(site_name, {"site_id": f"S{len(sites) + 1:03d}", "site_name": site_name})
            h_site.append({"heritage_id": hid, "site_id": sites[site_name]["site_id"], "rule": rule})

        # 인물 · 사건
        for p, rx in PERSON_RX.items():
            if rx.search(name) or rx.search(text):
                for role, evid, reign in mention_roles(text, name, rx, p):
                    h_person.append({"heritage_id": hid, "person_id": PERSON_ID[p], "role_est": role, "role_type": ROLE_TYPE[role],
                                     "in_reign": reign, "in_name": bool(rx.search(name)), "evidence": evid})
        best: dict[str, tuple[str, str]] = {}                     # 사건 → (역할, 근거 문장). 유산·사건 하나에 한 줄
        for (p, e), (role, evid) in person_event_pairs(text).items():
            if e not in best or PRIORITY[role] < PRIORITY[best[e][0]]:
                best[e] = (role, evid)
            # Q1 — 인물별로 묶으려면 '이 유산에서 이 인물이 이 사건에서 이런 역할'이 필요하다(인물→사건만 이으면 스치듯 나온 유산까지 딸려 온다).
            h_event_person.append({"heritage_id": hid, "person_id": PERSON_ID[p], "event_id": EVENT_ID[e], "event_name": e,
                                   "role_est": role, "evidence": evid})
        for e, (role, evid) in best.items():
            h_event.append({"heritage_id": hid, "event_id": EVENT_ID[e], "role_est": role, "evidence": evid})

    # 유산 간 언급(석탑 → 그 탑에서 나온 사리장엄구): 본문에 다른 유산의 이름이 통째로 나오면 잇는다(CQ4)
    squashed = {h["heritage_id"]: squash(h["name"]) for h in heritages}
    for h in heritages:
        body = squash(h["overview"])
        for oid, sq in squashed.items():
            if oid != h["heritage_id"] and len(sq) >= 8 and sq in body:       # 8자 미만 짧은 이름은 오탐이 많아 뺀다
                h_ref.append({"heritage_id": h["heritage_id"], "ref_heritage_id": oid})

    persons = [{"person_id": PERSON_ID[p], "person_name": p} for p in PERSONS]       # 인물 유형은 전처리 안에서만 쓴다(PERSONS)
    events = [{"event_id": EVENT_ID[e], "event_name": e} for e in EVENTS]

    tables = {
        "heritages": pd.DataFrame(heritages),
        "kinds": pd.DataFrame(kinds.values()),
        "types": pd.DataFrame(types.values()),
        "organizations": pd.DataFrame(orgs.values()),
        "eras": pd.DataFrame([{"era_id": ERA_ID[n], "era_name": n} for n in ERA_NODES]),
        "sites": pd.DataFrame(sites.values()),
        "persons": pd.DataFrame(persons),
        "events": pd.DataFrame(events),
        "heritage_site": pd.DataFrame(h_site),
        "heritage_owner": pd.DataFrame(h_owner),
        "heritage_person": pd.DataFrame(h_person),
        "heritage_event": pd.DataFrame(h_event),
        "heritage_event_person": pd.DataFrame(h_event_person),
        "heritage_ref": pd.DataFrame(h_ref),
    }
    for name, df in tables.items():
        df.to_csv(out / f"{name}.csv", index=False, encoding="utf-8-sig")   # 엑셀에서도 한글이 깨지지 않게
        print(f"{name:<16} {len(df):>6}줄  칸 {list(df.columns)}")

    check(tables)


# ── 점검 — CQ마다 답이 나올 만큼 뽑혔는지 ─────────────────────
def check(t: dict[str, pd.DataFrame]) -> None:
    h = t["heritages"].set_index("heritage_id")
    no = lambda ids: sorted(int(h.loc[i, "no"]) for i in ids)
    pid = {r.person_name: r.person_id for r in t["persons"].itertuples()}
    eid = {r.event_name: r.event_id for r in t["events"].itertuples()}
    print("\n── 점검 ──")

    he = t["heritage_event"]
    ui = he[(he.role_est == "의병") & he.event_id.isin([eid["임진왜란"], eid["정유재란"]])]
    print(f"CQ1 의병 유산 {ui.heritage_id.nunique()}건: {no(ui.heritage_id.unique())}")

    hs, sites_, orgs_ = t["heritage_site"], t["sites"], t["organizations"].set_index("org_id")
    for site in ("천마총", "금관총", "미추왕릉 지구"):
        sid = sites_.loc[sites_.site_name == site, "site_id"].iloc[0]
        ids = hs[hs.site_id == sid].heritage_id
        adm = h.loc[ids, "org_id"].map(orgs_.org_name).value_counts().to_dict()
        print(f"CQ2 {site} 유산 {len(ids)}건 · 관리기관 {adm}")

    ts = h[h.era_raw.fillna("").str.contains("통일신라")]
    top = ts.kind_name.value_counts()
    en = t["eras"].set_index("era_id").era_name
    tn = h[h.era_id.map(en) == "통일신라시대"]
    print(f"CQ3 통일신라시대 노드 {len(tn)}건 · 종목별 {tn.kind_name.value_counts().to_dict()}")
    only = tn[tn.era_basis == "원문"]
    print(f"    (원문으로 묶인 것만 {len(only)}건 · 종목별 {only.kind_name.value_counts().to_dict()} = 롤백했을 때의 답)")
    print(f"    참고: 원문에 '통일신라' 포함 {len(ts)}건 · 원문 표기 {ts.era_raw.nunique()}종")
    print("    Era 노드별:", {en[k]: {b: int(n) for b, n in g.era_basis.value_counts().items()} for k, g in h.dropna(subset=["era_id"]).groupby("era_id")},
          f"· 시대 관계 없음 {int(h.era_id.isna().sum())}건")

    hp = t["heritage_person"]
    mm, sm = pid["문무왕"], pid["신문왕"]
    start = set(hp[(hp.person_id == mm) & (hp.role_est == "건립·창건")].heritage_id)
    done = set(hp[(hp.person_id == sm) & (hp.role_est == "완성")].heritage_id)
    print(f"CQ4 문무왕 건립·창건 {no(start)} ∩ 신문왕 완성 {no(done)} → {no(start & done)}")
    ref = t["heritage_ref"]
    for hid in start & done:
        kids = ref[ref.ref_heritage_id == hid].heritage_id.tolist()
        print(f"     {h.loc[hid, 'name']}를 본문에서 언급하는 유산: {[h.loc[k, 'name'] for k in kids]}")

    sd = hp[hp.person_id == pid["선덕여왕"]]
    print(f"CQ5 선덕여왕 유산 {sd.heritage_id.nunique()}건 · 역할 {sd.role_est.value_counts().to_dict()}")


if __name__ == "__main__":
    here = Path(__file__).parent
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    main(args[0] if len(args) > 0 else str(here / "_data" / "heritage_raw.json"),
         args[1] if len(args) > 1 else str(here / "out"),
         infer_era="--no-infer-era" not in sys.argv)
