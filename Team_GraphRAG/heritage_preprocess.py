"""heritage_raw.json(경주 문화유산) → 지식그래프 적재용 CSV 전처리 — v2 (역량 질문 5개 + 팀 관계표 기준)

※ 아래 CQ별 설명 중 인물-유산 '역할'·'유산 간 언급'은 v1 설계다. 현재는 COMMEMORATES·TOMB_OF·FOUNDED_BY·COMPLETED_BY·REIGN_CONTEXT·POSTHUMOUS_CONTEXT·PARTICIPATED_IN·RELATED_EVENT
  관계 CSV로 나눠 만든다(MENTIONS_HERITAGE·EVENT_PERSON은 없음). 자세한 건 README 4-2.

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

EVENTS = {"임진왜란": ["임진왜란"], "정유재란": ["정유재란"], "병자호란": ["병자호란"],
          "비담의 난": [r"비담[^.]{0,40}반란", r"비담의\s*난"],           # 선덕여왕 재위기의 사건(Q05) — 인물 사전과 무관하게 문장에서 찾는다
          "백제군 침입": [r"백제군[^.]{0,40}침입"]}
PARTICIPATION_EVENTS = ("임진왜란", "정유재란", "병자호란")      # 의병·무신 인물이 참여한 사건(PARTICIPATED_IN)
REIGN_EVENTS = ("비담의 난", "백제군 침입")                      # 재위기 사건(RELATED_EVENT)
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

# Person.reignStart · reignEnd — 왕에 한해 넣는다(TTL). 삼국사기 기준 일반 지식이며 설명문에서 뽑은 값이 아니다(팀 확정 필요). 음수는 기원전.
REIGN_YEARS = {
    "혁거세": (-57, 4), "남해왕": (4, 24), "유리왕": (24, 57), "탈해왕": (57, 80), "파사왕": (80, 112), "지마왕": (112, 134),
    "일성왕": (134, 154), "아달라왕": (154, 184), "벌휴왕": (184, 196), "내해왕": (196, 230), "조분왕": (230, 247), "첨해왕": (247, 261),
    "미추왕": (262, 284), "유례왕": (284, 298), "기림왕": (298, 310), "흘해왕": (310, 356), "내물왕": (356, 402), "실성왕": (402, 417),
    "눌지왕": (417, 458), "자비왕": (458, 479), "소지왕": (479, 500), "지증왕": (500, 514), "법흥왕": (514, 540), "진흥왕": (540, 576),
    "진지왕": (576, 579), "진평왕": (579, 632), "선덕여왕": (632, 647), "진덕여왕": (647, 654), "태종무열왕": (654, 661), "문무왕": (661, 681),
    "신문왕": (681, 692), "효소왕": (692, 702), "성덕왕": (702, 737), "효성왕": (737, 742), "경덕왕": (742, 765), "혜공왕": (765, 780),
    "원성왕": (785, 798), "소성왕": (799, 800), "애장왕": (800, 809), "헌덕왕": (809, 826), "흥덕왕": (826, 836), "희강왕": (836, 838),
    "민애왕": (838, 839), "신무왕": (839, 839), "문성왕": (839, 857), "헌안왕": (857, 861), "경문왕": (861, 875), "헌강왕": (875, 886),
    "정강왕": (886, 887), "진성여왕": (887, 897), "효공왕": (897, 912), "신덕왕": (912, 917), "경명왕": (917, 924), "경애왕": (924, 927),
    "경순왕": (927, 935),
}

# 사람이 설명문 근거를 확인해 정한 인물-유산 관계 — TTL의 RELIC_OF · RESIDENCE_OF, 건립(FOUNDED_BY)
#   (유산 no, 인물) → (관계, 근거 문장에서 찾을 낱말). 근거 문장은 설명문에서 그대로 가져오고, 못 찾으면 전처리가 멈춘다.
REL_CONFIRMED = {
    ("4836", "김호"): ("RESIDENCE_OF", r"살았던 집"),          # 경주 월암종택 — 김호가 살았던 집
    ("11685", "최진립"): ("RESIDENCE_OF", r"살았던 곳"),        # 충의당 — 최진립이 살았던 곳(사랑채)
    ("3307", "김유신"): ("RESIDENCE_OF", r"집에 있던"),         # 경주 재매정 — 김유신 장군 집에 있던 우물
    ("7755", "최진립"): ("RELIC_OF", r"유품"),                 # 최진립전적및유품
    ("7738", "최계종"): ("FOUNDED_BY", r"세운 별장"),           # 육의당 — 최계종이 세운 별장
}
EXCAV_ALIAS = {"미추왕릉 지구": [r"미추왕릉\s*지구", r"미추왕릉"], "동궁과 월지": [r"안압지", r"월지"]}     # 출토지 원문 표기를 찾을 낱말(Site 이름과 다른 것)
_PART_RX = re.compile(r"(\d+)점\s*중\s*(\d+)점")                                                           # '2점 중 1점'


def is_excavation_site(site_name: str) -> bool:
    """유물의 출토지로 부르는 장소 — 무덤(…총)·지구·월지. 사찰·서원 등은 PART_OF_SITE로 둔다."""
    return site_name.endswith(("총", " 지구")) or site_name == "동궁과 월지"


def findspot(text: str, site_name: str) -> tuple[str, str | None]:
    """(출토지 원문 표기, 근거 문장) — 설명문에서 그 장소를 부른 낱말과 그 문장. 못 찾으면 (장소 이름, None)."""
    for pat in EXCAV_ALIAS.get(site_name, [re.escape(site_name)]):
        for sent in split_sentences(text):
            m = re.search(pat, sent)
            if m:
                return m.group(0), sent[:200]
    return site_name, None


def made_year(era_raw: str | None) -> int | None:
    """Heritage.madeYear — 시대 원문(ccceName)에 제작·건립 연도가 하나만 분명히 적힌 경우만. 세기·연대(1930년대)·범위(1509~1614)·연도가 둘 이상이면 비운다."""
    if not era_raw:
        return None
    t = re.sub(r"\d+\s*세기|\d+\s*c(?![a-z])|\d{3,4}\s*년대", " ", era_raw)
    t = re.sub(r"\d{3,4}\s*[∼~～\-–]\s*\d{3,4}", " ", t)
    years = set(re.findall(r"(?<!\d)\d{3,4}(?!\d)", t))
    return int(next(iter(years))) if len(years) == 1 else None


# 재위기(왕이 다스린 해). REIGN_CONTEXT(재위기 연결)를 만드는 데 쓴다 — 여기에 적은 왕만 판정한다.
REIGNS = {"선덕여왕": (632, 647)}
_YEAR = re.compile(r"(?<!\d)(\d{3,4})(?!\d)")
_REIGN_RANGE = re.compile(r"재위\s*\d{3,4}\s*[∼~\-–]\s*\d{3,4}")       # '재위 632∼647'은 재위 기간 설명이라 건립 연도가 아니다


def reign_info(person: str, clause: str, sentence: str) -> tuple[bool | None, int | None]:
    """절·문장이 말하는 일이 인물의 재위기에 일어났는가 → (True/False/None, 재위기 안의 연도).
    절 → 문장 순으로 본다. ① 연도(예: 634, (643))가 있으면 재위기 안인지 ② '○○왕 N년'이면 즉위 N년째 ③ '○○왕 때'면 재위기.
    None = 재위기를 적어 둔 왕이 아니거나 시기 정보가 없음."""
    if person not in REIGNS:
        return None, None
    start, end = REIGNS[person]
    alias = "|".join(map(re.escape, PERSONS[person][1]))
    for text in (clause, sentence):
        t = _REIGN_RANGE.sub("", text)
        years = [int(y) for y in _YEAR.findall(t)]
        for n in re.findall(rf"(?:{alias})\s*(\d{{1,2}})년", t):               # '선덕여왕 3년' → 634
            years.append(start + int(n) - 1)
        if years:
            inside = [y for y in years if start <= y <= end]
            return (True, inside[0]) if inside else (False, None)
        if re.search(rf"(?:{alias})(?:\s*\([^)]*\))?\s*(?:때|재위)", text):    # '선덕여왕(재위 632∼647) 때'
            return True, None
    return None, None


def mention_roles(text: str, name: str, rx: re.Pattern) -> list[tuple[str, str]]:
    """유산 한 건에서 한 인물의 (역할, 근거 문장) 목록(MENTIONS_PERSON의 role_est). 이름에 인물이 있으면 '능묘'(왕릉 등)·'언급'을 더한다."""
    found: dict[str, str] = {}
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
            found.setdefault(hit or "언급", sent[:200])
    if rx.search(name):
        found.setdefault("능묘" if re.search(r"릉|묘", name) else "언급", name)
    if len(found) > 1:
        found.pop("언급", None)                          # 구체적 역할이 있으면 '언급'은 지운다
    return list(found.items())




# ── 인물과 유산의 특수 관계 — 이미지로 정한 관계 설계(COMMEMORATES · TOMB_OF · FOUNDED_BY · COMPLETED_BY · REIGN_CONTEXT · POSTHUMOUS_CONTEXT)
_HAN = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]+")
_YEARS = re.compile(r"\d{3,4}\s*[∼~～\-]\s*\d{3,4}|\(\s*\)|\d{3,4}년?")


def plain(sentence: str) -> str:
    """한자·연도·괄호를 지워 이름과 낱말 사이의 거리를 줄인다('최진립貞武公 崔震立, 1568～1636을 향사' → '최진립을 향사')."""
    s = _YEARS.sub("", _HAN.sub("", sentence))
    return re.sub(r"\s+", " ", re.sub(r"[()（）,，·'‘’“”\"]", "", s))


# COMMEMORATES — 유산이 인물을 기리는가(서원·사당·비·정자 등). 인물 이름 뒤 24자 안에 기리는 낱말이 오고, 그 사이에 다른 주어가 없어야 한다.
COMMEMORATE_KEY = re.compile(r"향사|봉향|추모|배향|제향|제사|위패|사당|기리")
_SUBJECT_AFTER = re.compile(r"\s?(?:이|가|은|는|께서)(?![가-힣])")
_SUBJECT_IN = re.compile(r"[가-힣]+(?:이|가|은|는)\s")


def commemorated(text: str) -> dict[str, str]:
    """설명문에서 '이 유산이 기리는 인물' → {인물: 근거 문장}"""
    found: dict[str, str] = {}
    for sent in split_sentences(text):
        if not COMMEMORATE_KEY.search(sent):
            continue
        s = plain(sent)
        for p, rx in PERSON_RX.items():
            if p in found:
                continue
            for k in COMMEMORATE_KEY.finditer(s):
                before = [m for m in rx.finditer(s) if m.end() <= k.start()]
                if not before:
                    continue
                m = before[-1]
                if _SUBJECT_AFTER.match(s[m.end():m.end() + 4]):          # '문무왕이 …'처럼 인물이 주어면 기리는 대상이 아니다
                    continue
                mid = s[m.end():k.start()]
                if len(mid) <= 24 and not _SUBJECT_IN.search(mid) and "때" not in mid:
                    found[p] = sent[:200]
                    break
    return found


# FOUNDED_BY / COMPLETED_BY — 인물이 주어(이·가·은·는)이고 그 뒤에 짓는/완성하는 말이 오는 문장만. '문무왕 19년에 지었다'처럼 시기만 말한 문장은 뺀다.
_BUILD_V = re.compile(r"(?<!공을 )(?<!위엄을 )(?:세운|세웠|세워(?!진|졌)|세우고|세우기|창건(?!\s?연대)|건립|지었|짓기|짓게|지은|쌓았|쌓은|조성|설계|발원)")   # '공을 세웠다'·'세워진'(수동)·'창건 연대'는 짓는 일이 아니다
_DONE_V = re.compile(r"완성|완공|마무리|준공|낙성")


def agent_actions(text: str, rx: re.Pattern, person: str) -> dict[str, str]:
    """→ {'founded': 근거 문장, 'completed': 근거 문장} (있는 것만)"""
    out: dict[str, str] = {}
    others = [r for q, r in PERSON_RX.items() if q != person]
    for sent in split_sentences(text):
        for m in rx.finditer(sent):
            after = sent[m.end():]
            ag = re.match(r"(?:\([^)]*\))?\s?(?:이|가|은|는|께서)(?![가-힣])", after)
            if not ag:
                continue
            tail = after[ag.end():ag.end() + 100]
            cut = [x.start() for x in (r.search(tail) for r in others) if x]
            if cut:
                tail = tail[:min(cut)]                   # 다른 인물이 나오면 거기서 끊는다
            clause_tail = re.split(r"[,，.。]", tail)[0]       # 완성은 같은 절 안에서만 본다('불경의 완성을 위하여'처럼 멀리 떨어진 낱말은 뺀다)
            d, b = _DONE_V.search(clause_tail), _BUILD_V.search(tail)
            if d and not NEGATED.search(clause_tail[d.end():d.end() + 12]):
                out.setdefault("completed", sent[:200])
            elif b and not NEGATED.search(tail[b.end():b.end() + 12]):
                out.setdefault("founded", sent[:200])
    return out


# REIGN_CONTEXT — 인물이 '창건한 사람'이 아니라 '창건 시기의 왕'일 때(재위기 연결). kind: 건립 / 창건 / 사건
_TEMPLE_SUBJ = re.compile(r"([가-힣]{2,4}사)(?:는|은|가|이)(?![가-힣])")


_DONE_V = re.compile(r"완성|완공|준공|낙성|마무리")


def reign_contexts(text: str, person: str, rx: re.Pattern) -> list[dict]:
    """재위기에 일어난 일을 말하는 절 → [{kind, year, evidence, temple}] (유산·kind마다 첫 문장만)
    kind: 창건 · 건립 · 완성 · 사건. '완성'은 완성·완공 낱말이 든 절에 재위기 안의 연도가 직접 적힌 경우(같은 문장에 인물이 나오면 인물 없는 뒤 절도 본다)."""
    out: dict[str, dict] = {}
    for sent in split_sentences(text):
        if not rx.search(sent):
            continue
        clauses = split_clauses(sent)
        for clause in clauses:
            if not rx.search(clause):
                continue
            flag, year = reign_info(person, clause, sent)
            if flag is not True:
                continue
            if re.search(r"창건", clause) or (re.search(r"세웠|세운|세워|발원", clause) and _TEMPLE_SUBJ.search(plain(sent))):
                kind = "창건"
            elif re.search(r"건립|지었|짓게|쌓았|쌓은|조성|세웠|세운|세워", clause):
                kind = "건립"
            elif _DONE_V.search(clause) and not NEGATED.search(clause[_DONE_V.search(clause).end():_DONE_V.search(clause).end() + 12]):
                kind = "완성"
            elif ROLE_RULES[3][1].search(clause):          # '사건' 낱말(반란·침입·전투 …)
                kind = "사건"
            else:
                continue
            m = _TEMPLE_SUBJ.search(plain(sent))
            out.setdefault(kind, {"kind": kind, "year": year, "evidence": sent[:200], "temple": m.group(1) if m else None})
        for clause in clauses:                              # 인물이 없는 뒤 절의 완성 표현 — 재위기 안의 연도가 그 절에 직접 있을 때만
            mm = _DONE_V.search(clause)
            if rx.search(clause) or not mm or NEGATED.search(clause[mm.end():mm.end() + 12]):
                continue
            flag, year = reign_info(person, clause, clause)
            if flag is True and year is not None:
                out.setdefault("완성", {"kind": "완성", "year": year, "evidence": sent[:200], "temple": None})
    return list(out.values())


# 활동지(PARTICIPATED_IN.area) — 설명문에 적힌 지명을 남긴다(거르는 조건이 아님)
PLACE_RX = re.compile(r"경주성|영천성|서생포|울산|여천|쌍령|이천|남한산성|험천|부산|영천|경주")


def areas_in(sentence: str) -> list[str]:
    quoted = re.sub(r"['‘“\"].*?['’”\"]", "", sentence)          # 따옴표 안(옛 명칭 '경주탑동김헌용고가옥' 같은 이름)의 지명은 활동지가 아니다
    return list(dict.fromkeys(PLACE_RX.findall(plain(quoted))))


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
        evs = [e for e in PARTICIPATION_EVENTS if EVENT_RX[e].search(sent)]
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


# 이름만으로는 만들어지지 않는 장소(서원·향교·암자·왕릉·마을·절터·연못) — 유산 이름에 아래 낱말이 들어 있으면 그 장소에 넣는다.
# 기준: 대표 유산(이름이 곧 그 장소)과 딸린 유산이 함께 있거나, 설명문이 유물의 출토지로 부르는 곳. 넓은 지역(남산·낭산·대릉원)·지명(○○동)·문중은 장소로 만들지 않는다.
SITE_EXTRA = {
    "경주향교": r"향교",
    "옥산서원": r"옥산서원",
    "독락당": r"독락당",
    "숭덕전": r"숭덕전",
    "석굴암": r"석굴암",
    "백운암": r"백운암",
    "장항리 사지": r"장항리",
    "천군동 사지": r"천군동",
    "무열왕릉": r"무열왕릉",            # '태종무열왕릉비'도 이 능에 딸린 비
    "원성왕릉": r"원성왕릉",
    "성덕왕릉": r"성덕왕릉",
    "동궁과 월지": r"월지|안압지",       # 안압지 출토 유물의 출토지
    "양동마을": r"양동(?:마을|\s|의)",
    "대릉원": r"대릉원",                # '경주 대릉원 일원' — 지정 이름이 '○○ 일원'이면 그 곳을 대표한다
    "감산사": r"감산사",                # 감산사지 삼층석탑 · 감산사 석조비로자나불좌상 (탑과 불상이 함께 있는 절)
}
# 장소 별칭(같은 곳은 노드 하나) — 유산 이름이 별칭과 같아도 그 장소의 대표다
SITE_ALIAS = {
    "동궁과 월지": ["월지", "안압지"],
    "양동마을": ["양동 마을"],
    "월성": ["반월성"],
    "사천왕사": ["신유림"],
    "미추왕릉 지구": ["미추왕릉"],
}
SITE_EXTRA_RX = {k: re.compile(v) for k, v in SITE_EXTRA.items()}


def canon(s: str) -> str:
    """이름 맞대기용 — 앞의 '경주'와 공백을 지운다('경주 분황사지' → '분황사지', '경주향교' → '향교')."""
    return re.sub(r"^경주", "", re.sub(r"\s+", "", s))


def site_role(heritage_name: str, site_name: str) -> str:
    """유산이 그 장소를 '대표'하는가, 장소의 '일부'인가. 이름이 장소 이름(또는 장소+'지'·'일원', '○○ 지구'에서 '지구'를 뗀 이름, 별칭)과 같으면 대표.
    종목(사적 등)은 보지 않는다 — 경주향교(시도유형문화유산)·독락당(보물)·양동마을(국가민속)도 대표 유산이기 때문이다."""
    n, s = canon(heritage_name), canon(site_name)
    cands = {s, s + "지", s + "일원"} | {canon(a) for a in SITE_ALIAS.get(site_name, [])}
    if site_name.endswith(" 지구"):
        cands.add(canon(site_name[: -len(" 지구")]))
    return "대표" if n in cands else "일부"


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
# 묶은 근거는 Heritage.era_basis에 남긴다 — '원문'(원문에 시대 이름이 있다) / '연도 환산'(연도·세기만 있어 계산했다 — 조성·제작·건립·인출 연도만, 보수·중수는 제외). '본문 기재'는 사람이 확인한 뒤에만 쓰므로 지금은 0건.
# '통일신라 포함' 같은 원문 조건 질문은 era_raw로, 시대 단위 질문은 Era로 푼다.
ERA_NODES = ["삼국", "신라", "통일신라", "고려", "조선", "근대"]
ERA_ID = {name: f"E{i:02d}" for i, name in enumerate(ERA_NODES, start=1)}


def era_from_text(raw: str | None) -> str | None:
    """원문에 시대 이름이 있으면 그 시대. 위에서부터 처음 맞는 규칙 — '통일신라'를 '신라'보다 먼저 본다."""
    if not raw:
        return None
    if "통일신라" in raw:
        return "통일신라"
    if "삼국" in raw and "신라" not in raw.replace("삼국(신라)", ""):
        return "삼국"
    if "신라" in raw:
        return "신라"
    if "조선" in raw:                       # '고려시대 ∼ 조선후기'처럼 두 시대에 걸친 값은 조선으로 간다
        return "조선"
    if "고려" in raw:
        return "고려"
    if "근대" in raw:
        return "근대"
    return None


# ▼▼▼ 롤백 대상 — 연대·세기만 적혀 있어 사람이 시대를 정한 것(era_basis = '연도 환산') ▼▼▼
# {no: (시대, 근거)}.  이 표를 비우거나 `--no-infer-era`로 돌리면 이 유산들은 Era 관계가 없어지고 era_raw만 남는다.
ERA_INFERRED: dict[str, tuple[str, str]] = {
    # 세기·연대만 적힌 것 (9건)
    "2474":  ("통일신라", "7세기 말 — 통일(676) 이후"),
    "3313":  ("통일신라", "7c후반~8c전반"),
    "3318":  ("신라",     "3c말~4c초 — 통일 이전 신라"),
    "3327":  ("신라",     "7세기 중반 — 통일(676) 이전으로 봄(경계라 애매)"),
    "3325":  ("통일신라", "경덕왕 19년(760)"),
    "2271":  ("조선",     "16~17세기"),
    "2472":  ("조선",     "1509~1614년"),
    "2473":  ("조선",     "15~17세기 — 15세기는 조선 초(1392~)"),
    "17345": ("조선",     "1573년(선조 6)"),
    # 연도가 여러 개 적힌 조선 시기 기록물·불상 (3건)
    "19746": ("조선",     "구안 1523년(중종 18), 신안 1741년(영조 17)"),
    "19747": ("조선",     "당하제명기 1426년(세종 8), 도선생안 1622년(광해군 14)"),
    "20619": ("조선",     "1609년(광해군 1) 조성, 1775년(영조 51) 개금보수"),
}
# 위 12건과 별도 — 근대 노드를 채우는 연도만 적힌 3건(근대 노드를 안 쓰면 이 표도 비운다)
ERA_INFERRED_EXTRA: dict[str, tuple[str, str]] = {
    "22232": ("근대", "1930년대"),
    "15226": ("근대", "1932년경"),
    "15228": ("근대", "1919년"),
}
# ▲▲▲ 롤백 대상 끝 ▲▲▲


def era_of(no: str, raw: str | None, infer: bool) -> tuple[str | None, str | None]:
    """(시대 노드 이름, 근거) — 근거는 '원문' · '연도 환산' · None(묶지 않음)."""
    e = era_from_text(raw)
    if e:
        return e, "원문"
    if infer and no in {**ERA_INFERRED, **ERA_INFERRED_EXTRA}:
        return {**ERA_INFERRED, **ERA_INFERRED_EXTRA}[no][0], "연도 환산"
    return None, None


# ── 실행 ─────────────────────────────────────────────────
def main(src: str, out_dir: str, infer_era: bool = True) -> None:
    raw = json.loads(Path(src).read_text(encoding="utf-8"))
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    kinds: dict[str, dict] = {}
    orgs: dict[str, dict] = {}
    sites: dict[str, dict] = {}
    heritages = []
    hid_g: dict[str, str | None] = {}                                      # 유산 id → 1단 분류(유물 · 유적건조물 …)
    hid_s: dict[str, str | None] = {}                                      # 유산 id → 4단 분류(탑 · 불상 …)
    hid_text: dict[str, str] = {}
    h_site, h_event, h_owner = [], [], []
    h_relic, h_resid = [], []                                              # RELIC_OF · RESIDENCE_OF
    h_comm, h_tomb, h_found, h_done, h_post = [], [], [], [], []          # COMMEMORATES · TOMB_OF · FOUNDED_BY · COMPLETED_BY · POSTHUMOUS_CONTEXT
    reign_rows: list[dict] = []                                           # REIGN_CONTEXT (Heritage·Site → Person)
    part_rows: list[dict] = []                                            # PARTICIPATED_IN 모으는 중(나중에 (인물, 사건, 역할)로 묶는다)

    for rec in raw:
        hid = rec["id"]                                  # 청크·임베딩의 heritage_id와 같은 값 — 벡터 검색과 그대로 잇는다
        name = clean(rec["ccbaMnm1"])
        text = clean_text = "\n".join(l.strip() for l in str(rec.get("content") or "").splitlines() if l.strip())

        kind = clean(rec["ccmaName"])
        kinds.setdefault(kind, {"name": kind})

        # 유형 — 노드가 아니라 유산 속성 g(1단)·b(2단)·m(3단)·s(4단). 원문 gcodeName·bcodeName·mcodeName·scodeName 그대로, 빈칸은 None(null)
        # 원문의 반복('무덤>무덤', '전적류>전적류')은 고치지 않는다
        g, b, m, s = (clean(rec.get(k)) or None for k in ("gcodeName", "bcodeName", "mcodeName", "scodeName"))
        hid_g[hid] = g
        hid_s[hid] = s

        admin = clean(rec["ccbaAdmin"])
        orgs.setdefault(admin, {"org_id": f"O{len(orgs) + 1:03d}", "name": admin})
        owner = clean(rec.get("ccbaPoss"))               # 소유자 — 관리기관과 같은 이름이면 같은 Organization 노드(원문 표기는 합치지 않는다)
        if owner:
            orgs.setdefault(owner, {"org_id": f"O{len(orgs) + 1:03d}", "name": owner})
            h_owner.append({"heritage_id": hid, "org_id": orgs[owner]["org_id"]})

        era_raw = raw_strip(rec.get("ccceName"))         # CQ3 — 원문은 한 글자도 고치지 않고 값으로 둔다
        era_name, era_basis = era_of(str(rec["no"]), era_raw, infer_era)

        hanja = clean(rec.get("ccbaMnm2"))
        heritages.append({"heritage_id": hid, "no": rec["no"], "name": name,
                          "displayName": re.sub(r"^경주\s+", "", name) or name,       # 표시 이름 — 앞의 '경주 '를 뺀 이름(TTL은 뜻을 정하지 않아 이렇게 해석)
                          "aliases": hanja or None,                                  # 다른 이름 — 한자 명칭(ccbaMnm2). 여러 개면 '|'로 잇는다
                          "eraRaw": era_raw, "eraBasis": era_basis, "madeYear": made_year(era_raw),
                          "lat": to_coord(rec.get("latitude")), "lon": to_coord(rec.get("longitude")), "body": text,
                          "g": g, "b": b, "m": m, "s": s, "kind_name": kind,
                          "org_id": orgs[admin]["org_id"], "era_id": ERA_ID[era_name] if era_name else None})
        hid_text[hid] = text

        # 유적 — 이름 → 본문 순
        found = [(k, "이름") for k, _ in sites_from_name(name)] or [(k, "본문 출토") for k in sites_from_text(text)]
        found += [(k, "본문 지구") for k in sites_from_district(text)]
        found += [(SITE_PARENT[k], "상위 유적") for k, _ in list(found) if k in SITE_PARENT]
        found += [(k, "사전") for k, rx in SITE_EXTRA_RX.items() if rx.search(name)]
        site_rule: dict[str, str] = {}
        for k, r in found:
            site_rule.setdefault(k, r)                       # 같은 유적이 두 규칙에 걸리면 먼저 걸린 규칙을 남긴다
        for site_name, rule in site_rule.items():
            sites.setdefault(site_name, {"site_id": f"S{len(sites) + 1:03d}", "name": site_name})
            h_site.append({"heritage_id": hid, "site_id": sites[site_name]["site_id"], "rule": rule, "site_role": site_role(name, site_name)})
        own_sites = [k for k, r in site_rule.items() if r == "이름"]          # 이름에 든 유적(절이면 그 절)

        # 인물 — MENTIONS_PERSON {role, role_est, evidence} + 특수 관계
        tomb_like = bool(re.search(r"(?:릉|묘)$", name))                      # 이름이 무덤('…릉'·'…묘'로 끝남 — '…릉 석상'·'…릉비'는 무덤이 아니다)
        comm = commemorated(text)
        for p, rx in PERSON_RX.items():
            if not (rx.search(name) or rx.search(text)):
                continue
            for role_est, evid in mention_roles(text, name, rx):
                if role_est == "유언" and p in REIGNS:                           # 재위기도 묘주도 아닌 사후의 연결
                    h_post.append({"heritage_id": hid, "person_id": PERSON_ID[p], "kind": "유언", "evidence": evid})
            if tomb_like and rx.search(name):
                h_tomb.append({"heritage_id": hid, "person_id": PERSON_ID[p]})
            if p in comm:
                h_comm.append({"heritage_id": hid, "person_id": PERSON_ID[p], "evidence": comm[p]})
            if not tomb_like:                                                  # 무덤은 누가 '지은' 것이 아니라 누구의 무덤이다
                acts = agent_actions(text, rx, p)
                if "founded" in acts:
                    h_found.append({"heritage_id": hid, "person_id": PERSON_ID[p], "evidence": acts["founded"]})
                if "completed" in acts:
                    h_done.append({"heritage_id": hid, "person_id": PERSON_ID[p], "evidence": acts["completed"]})
            if (str(rec["no"]), p) in REL_CONFIRMED:                           # 사람이 확인한 관계 — RELIC_OF · RESIDENCE_OF · FOUNDED_BY
                rel, key = REL_CONFIRMED[(str(rec["no"]), p)]
                evid = next((sn[:200] for sn in split_sentences(text) if re.search(key, sn) and rx.search(sn)), None)
                assert evid, f"확인한 관계의 근거 문장을 못 찾음: {rec['no']} {p} {key}"
                if rel == "RELIC_OF":
                    h_relic.append({"heritage_id": hid, "person_id": PERSON_ID[p], "evidence": evid})
                elif rel == "RESIDENCE_OF":
                    h_resid.append({"heritage_id": hid, "person_id": PERSON_ID[p], "evidence": evid})
                elif not any(r["heritage_id"] == hid and r["person_id"] == PERSON_ID[p] for r in h_found):
                    h_found.append({"heritage_id": hid, "person_id": PERSON_ID[p], "evidence": evid})
            if p in REIGNS:                                                    # 재위기 연결(Heritage → Person, 절이 창건됐으면 Site → Person도)
                for ctx in reign_contexts(text, p, rx):
                    reign_rows.append({"source": "Heritage", "heritage_id": hid, "person": p, **ctx, "own_sites": own_sites})

        # 사건 — RELATED_EVENT(Heritage → Event {evidence}) · PARTICIPATED_IN(Person → Event)을 위한 재료
        best: dict[str, tuple[str, str]] = {}                     # 사건 → (역할, 근거 문장). 유산·사건 하나에 한 줄
        for (p, e), (role, evid) in person_event_pairs(text).items():
            if e not in best or PRIORITY[role] < PRIORITY[best[e][0]]:
                best[e] = (role, evid)
            part_rows.append({"person": p, "event": e, "role": role, "evidence": evid, "source_id": hid, "no": int(rec["no"])})
        for e, (role, evid) in best.items():
            h_event.append({"heritage_id": hid, "event_id": EVENT_ID[e], "evidence": evid})
        for ctx in [c for c in reign_rows if c["heritage_id"] == hid and c["kind"] == "사건"]:   # 재위기 사건(비담의 난·백제군 침입)
            for e in REIGN_EVENTS:
                if EVENT_RX[e].search(ctx["evidence"]) and not any(r["heritage_id"] == hid and r["event_id"] == EVENT_ID[e] for r in h_event):
                    h_event.append({"heritage_id": hid, "event_id": EVENT_ID[e], "evidence": ctx["evidence"]})

    # '○○ 지구' 장소 — 이름이 '지구'를 뗀 이름과 같은 유산(경주 미추왕릉 → 미추왕릉 지구)은 그 지구의 대표 유산이다(본문이 지구를 적지 않아도 잇는다)
    for site_name, sv in list(sites.items()):
        if site_name.endswith(" 지구"):
            for h in heritages:
                if site_role(h["name"], site_name) == "대표" and not any(r["heritage_id"] == h["heritage_id"] and r["site_id"] == sv["site_id"] for r in h_site):
                    h_site.append({"heritage_id": h["heritage_id"], "site_id": sv["site_id"], "rule": "이름(지구)", "site_role": "대표"})

    # ④ 이름 규칙 — 이름이 장소 이름으로 시작하고 뒤에 말이 더 있으면 그 장소에 속한다('기림사삼층석탑' → 기림사). 이미 걸린 (유산, 장소)는 건너뛴다
    have = {(r["heritage_id"], r["site_id"]) for r in h_site}
    for site_name, sv in sites.items():
        cs = canon(site_name)
        if len(cs) < 3:
            continue
        for h in heritages:
            cn = canon(h["name"])
            if cn.startswith(cs) and len(cn) > len(cs) and (h["heritage_id"], sv["site_id"]) not in have:
                h_site.append({"heritage_id": h["heritage_id"], "site_id": sv["site_id"], "rule": "이름(접두)", "site_role": site_role(h["name"], site_name)})
                have.add((h["heritage_id"], sv["site_id"]))

    # ② FOUND_IN — 유물이 어느 석탑 안에서 발견됐다고 설명문이 말하고(발견·출토 + 탑), 그 석탑 이름이 유물 이름 또는 설명문에 나오며, 같은 장소에 속할 때.
    #    그 밖에 유물 이름에 다른 지정 유산의 이름이 들어 있으면(가장 긴 이름) 그 유산 안의 유물이다.
    site_of: dict[str, set] = {}
    for r in h_site:
        site_of.setdefault(r["heritage_id"], set()).add(r["site_id"])
    towers = [h for h in heritages if hid_s.get(h["heritage_id"]) == "탑"]
    h_foundin = []
    for h in heritages:
        u = h["heritage_id"]
        if hid_g.get(u) != "유물":
            continue
        sent = next((sn for sn in split_sentences(hid_text[u]) if re.search(r"발견|출토", sn) and "탑" in sn), None)
        hit = False
        for tw in (towers if sent else []):
            tn = squash(re.sub(r"^경주\s*", "", tw["name"]))
            if (site_of.get(u, set()) & site_of.get(tw["heritage_id"], set())) and (tn in squash(h["name"]) or tn in squash(hid_text[u])):
                h_foundin.append({"heritage_id": u, "target_id": tw["heritage_id"], "evidence": sent[:200]})
                hit = True
        if hit:
            continue
        un = squash(h["name"])
        cands = [(len(squash(re.sub(r"^경주\s*", "", o["name"]))), o) for o in heritages
                 if o["heritage_id"] != u and len(squash(re.sub(r"^경주\s*", "", o["name"]))) >= 4
                 and squash(re.sub(r"^경주\s*", "", o["name"])) in un]
        if cands:
            o = max(cands, key=lambda x: x[0])[1]
            h_foundin.append({"heritage_id": u, "target_id": o["heritage_id"], "evidence": f"유물 이름에 '{o['name']}'이 들어 있다"})
    in_heritage = {r["heritage_id"] for r in h_foundin}                  # ② 이 걸린 유물에는 장소 관계(소속)를 만들지 않는다

    # 장소 관계 — 한 (유산, 장소)에는 하나만. 순서: ①대표(REPRESENTS_SITE) → ②FOUND_IN → ③출토지 유물(EXCAVATED_FROM) → ④소속(PART_OF_SITE {basis}) → ⑤설명문(위치)
    sid_name = {v["site_id"]: k for k, v in sites.items()}
    h_part, h_repr, h_exc = [], [], []
    NAME_RULES = ("이름", "사전", "이름(지구)", "이름(접두)")           # 이름으로 정한 소속 = basis '명칭', 나머지(설명문)는 '위치'
    for r in h_site:
        sname = sid_name[r["site_id"]]
        if r["site_role"] == "대표":
            h_repr.append({"heritage_id": r["heritage_id"], "site_id": r["site_id"], "rule": r["rule"]})
        elif r["heritage_id"] in in_heritage:
            continue
        elif hid_g.get(r["heritage_id"]) == "유물" and is_excavation_site(sname):
            text_ = hid_text[r["heritage_id"]]
            raw_spot, evid = findspot(text_, sname)
            pm = _PART_RX.search(text_)
            h_exc.append({"heritage_id": r["heritage_id"], "site_id": r["site_id"], "findspotRaw": raw_spot,
                          "part": f"{pm.group(1)}점 중 {pm.group(2)}점" if pm else None, "evidence": evid})
        else:
            h_part.append({"heritage_id": r["heritage_id"], "site_id": r["site_id"], "rule": r["rule"],
                           "basis": "명칭" if r["rule"] in NAME_RULES else "위치"})

    # 재위기 연결 정리: 절이 창건된 경우(kind '창건')는 유산 줄(Heritage → Person)에 더해, 그 절(Site) → Person도 한 줄 만든다
    reign_out: list[dict] = []
    site_seen: set = set()
    for r in reign_rows:
        reign_out.append({"source_label": "Heritage", "source_id": r["heritage_id"], "person_id": PERSON_ID[r["person"]],
                          "kind": r["kind"], "year": r["year"], "evidence": r["evidence"]})
        if r["kind"] == "창건":
            temple = (r["own_sites"][0] if r["own_sites"] else None) or r["temple"]
            if temple:
                site_key = temple if temple.endswith(("사", "총")) else temple
                if site_key not in sites:
                    sites[site_key] = {"site_id": f"S{len(sites) + 1:03d}", "name": site_key}
                key = (site_key, r["person"], r["kind"])
                if key not in site_seen:
                    site_seen.add(key)
                    reign_out.append({"source_label": "Site", "source_id": sites[site_key]["site_id"], "person_id": PERSON_ID[r["person"]],
                                      "kind": r["kind"], "year": r["year"], "evidence": r["evidence"]})
    # PARTICIPATED_IN: (인물, 사건, 역할)마다 한 줄 — 근거는 유산 번호가 가장 앞선 문장, 활동지는 모든 근거 문장에서 모은다
    grouped: dict[tuple, list[dict]] = {}
    for r in part_rows:
        grouped.setdefault((r["person"], r["event"], r["role"]), []).append(r)
    participated = []
    for (p, e, role), rows_ in sorted(grouped.items(), key=lambda kv: (PERSON_ID[kv[0][0]], EVENT_ID[kv[0][1]], PRIORITY[kv[0][2]])):
        first = min(rows_, key=lambda x: x["no"])
        area = list(dict.fromkeys(a for x in sorted(rows_, key=lambda x: x["no"]) for a in areas_in(x["evidence"])))
        participated.append({"person_id": PERSON_ID[p], "event_id": EVENT_ID[e], "role": role, "area": ", ".join(area) or None,
                             "evidence": first["evidence"], "source_id": first["source_id"]})

    persons = [{"person_id": PERSON_ID[p], "name": p, "reignStart": REIGN_YEARS.get(p, (None, None))[0],
                "reignEnd": REIGN_YEARS.get(p, (None, None))[1]} for p in PERSONS]       # 인물 유형은 전처리 안에서만 쓴다(PERSONS)
    events = [{"event_id": EVENT_ID[e], "name": e} for e in EVENTS]

    tables = {
        "heritages": pd.DataFrame(heritages),
        "kinds": pd.DataFrame(kinds.values()),
        "organizations": pd.DataFrame(orgs.values()),
        "eras": pd.DataFrame([{"era_id": ERA_ID[n], "name": n} for n in ERA_NODES]),
        "sites": pd.DataFrame(sites.values()),
        "persons": pd.DataFrame(persons),
        "events": pd.DataFrame(events),
        "heritage_site": pd.DataFrame(h_part),
        "heritage_represents_site": pd.DataFrame(h_repr),
        "heritage_excavated": pd.DataFrame(h_exc),
        "heritage_found_in": pd.DataFrame(h_foundin),
        "heritage_owner": pd.DataFrame(h_owner),
        "heritage_commemorates": pd.DataFrame(h_comm),
        "heritage_relic_of": pd.DataFrame(h_relic),
        "heritage_residence_of": pd.DataFrame(h_resid),
        "heritage_tomb_of": pd.DataFrame(h_tomb).drop_duplicates(),
        "heritage_founded_by": pd.DataFrame(h_found),
        "heritage_completed_by": pd.DataFrame(h_done),
        "reign_context": pd.DataFrame(reign_out),
        "heritage_posthumous": pd.DataFrame(h_post),
        "person_event": pd.DataFrame(participated),
        "heritage_event": pd.DataFrame(h_event),
    }
    for name, df in tables.items():
        df.to_csv(out / f"{name}.csv", index=False, encoding="utf-8-sig")   # 엑셀에서도 한글이 깨지지 않게
        print(f"{name:<16} {len(df):>6}줄  칸 {list(df.columns)}")

    check(tables)


# ── 점검 — 질문마다 답이 나올 만큼 뽑혔는지 ─────────────────────
def check(t: dict[str, pd.DataFrame]) -> None:
    h = t["heritages"].set_index("heritage_id")
    no = lambda ids: sorted(int(h.loc[i, "no"]) for i in ids)
    pname = t["persons"].set_index("person_id").name
    ename = t["events"].set_index("event_id").name
    mm = {v: k for k, v in pname.items()}
    print("\n── 점검 ──")

    pe = t["person_event"]
    ui = pe[(pe.role == "의병") & pe.event_id.map(ename).isin(["임진왜란", "정유재란"])]
    print(f"Q01 의병(임진·정유) 참여 인물 {ui.person_id.nunique()}명 · PARTICIPATED_IN {len(ui)}줄")
    rel = set()
    for f in ("heritage_commemorates", "heritage_relic_of", "heritage_residence_of", "heritage_founded_by"):
        d = t[f]
        rel |= set(d[d.person_id.isin(ui.person_id)].heritage_id)
    print(f"    그 인물을 기리거나(COMMEMORATES)·유품(RELIC_OF)·살았던 집(RESIDENCE_OF)·세운(FOUNDED_BY) 유산 {len(rel)}건: {no(rel)}")

    ex, sites_, orgs_ = t["heritage_excavated"], t["sites"], t["organizations"].set_index("org_id")
    for site in ("천마총", "금관총", "미추왕릉 지구"):
        sid = sites_.loc[sites_.name == site, "site_id"].iloc[0]
        ids = ex[ex.site_id == sid].heritage_id
        adm = h.loc[ids, "org_id"].map(orgs_.name).value_counts().to_dict()
        print(f"Q02 {site} 출토 유물 {len(ids)}건(EXCAVATED_FROM) · 관리기관 {adm}")

    en = t["eras"].set_index("era_id").name
    tn = h[h.era_id.map(en) == "통일신라"]
    rel_ = tn[tn.g == "유물"]
    print(f"C05 통일신라 g별 {tn.g.value_counts().to_dict()} · 무덤 b='무덤' {int((h.b == '무덤').sum())} / 왕릉 m='왕실무덤' {int((h.m == '왕실무덤').sum())}")
    print(f"Q03 통일신라 유물 {len(rel_)}건 · 종목별 {rel_.kind_name.value_counts().to_dict()}")
    only = rel_[rel_.eraBasis == "원문"]
    print(f"    (원문으로 묶인 것만 {len(only)}건) · 통일신라 전체 {len(tn)}건(원문만 {int((tn.eraBasis == '원문').sum())}건) · 시대 관계 없음 {int(h.era_id.isna().sum())}건")

    fb, cb = t["heritage_founded_by"], t["heritage_completed_by"]
    both = set(fb[fb.person_id == mm["문무왕"]].heritage_id) & set(cb[cb.person_id == mm["신문왕"]].heritage_id)
    fi = t["heritage_found_in"]
    print(f"Q04 FOUNDED_BY(문무왕) ∩ COMPLETED_BY(신문왕) → {no(both)} · FOUND_IN {[(int(h.loc[a, 'no']), int(h.loc[b, 'no'])) for a, b in zip(fi.heritage_id, fi.target_id)]}(유물 → 석탑)")

    rc = t["reign_context"]
    sd = rc[rc.person_id == mm["선덕여왕"]]
    print(f"Q05 REIGN_CONTEXT(선덕여왕) {len(sd)}줄: 출발 {sd.source_label.value_counts().to_dict()} · kind {sd.kind.value_counts().to_dict()}")
    print(f"    REPRESENTS_SITE {len(t['heritage_represents_site'])} · PART_OF_SITE {len(t['heritage_site'])} · EXCAVATED_FROM {len(ex)} · "
          f"RELIC_OF {len(t['heritage_relic_of'])} · RESIDENCE_OF {len(t['heritage_residence_of'])} · madeYear 있는 유산 {int(h.madeYear.notna().sum())}건")
    print(f"    TOMB_OF {len(t['heritage_tomb_of'])} · POSTHUMOUS_CONTEXT {len(t['heritage_posthumous'])} · COMMEMORATES {len(t['heritage_commemorates'])} · FOUNDED_BY {len(fb)} · COMPLETED_BY {len(cb)}")


if __name__ == "__main__":
    here = Path(__file__).parent
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    main(args[0] if len(args) > 0 else str(here / "_data" / "heritage_raw.json"),
         args[1] if len(args) > 1 else str(here / "out"),
         infer_era="--no-infer-era" not in sys.argv)
