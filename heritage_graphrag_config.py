"""5단계 — GraphRAG 조정: 스타터 노트북의 ✏️ 칸 세 개를 이 파일 하나로 관리한다
  EXPAND_CYPHER  (노트북 5-2)  벡터가 찾은 유산 id에서 우리 그래프로 넓히는 질의
  SCHEMA_NOTES   (노트북 5-3)  Text2Cypher에 주는 보충 설명 — 스키마만 보고는 알 수 없는 값의 뜻·규칙
  EXAMPLES       (노트북 5-3)  Text2Cypher 예문(질문, Cypher) 3개 이하
  OUR_CQ         (노트북 1-1)  우리 조 역량 질문 5개와 기대 답

노트북에서 쓰는 법: 5-2·5-3 셀의 정의를 지우고 아래 한 줄로 바꾼다(노트북을 이 폴더에서 실행할 때).
    from heritage_graphrag_config import EXPAND_CYPHER, SCHEMA_NOTES, EXAMPLES, OUR_CQ
노트북이 다른 폴더에 있으면 이 파일의 세 값을 각 셀에 복사해 붙여도 같다.

규칙(스타터): 예문은 공통 질문·우리 역량 질문과 다른 질문으로 3개까지 — 정답을 미리 알려 주는 셈이라서.
숨은 질문을 받은 뒤에는 이 파일을 바꾸지 않는다. 예문·확장 질의가 실제로 도는지는 heritage_verify.py가 확인한다.
"""

# ── 5-2 그래프 확장 ──────────────────────────────────────────
# 결과 열 이름(id · heritage · links)은 스타터가 쓰므로 그대로 둔다. links는 '관계 방향 대상(역할)' 문장 목록.
# 대상 이름은 노드마다 이름 칸이 달라(name · person_name · era_name …) 있는 것을 쓴다.
EXPAND_CYPHER = """
MATCH (h:Heritage:MP) WHERE h.id IN $ids
OPTIONAL MATCH (h)-[r]-(n:MP)
WITH h, r, n, CASE WHEN r IS NOT NULL AND startNode(r) = h THEN '→' ELSE '←' END AS dir
WITH h, collect(DISTINCT type(r) + ' ' + dir + ' ' +
        coalesce(n.name, n.person_name, n.era_name, n.kind_name, n.type_name, n.org_name, n.site_name, n.event_name, n.id, '') +
        CASE WHEN r.role_est IS NOT NULL THEN ' (' + r.role_est + ')' ELSE '' END)[..20] AS links
RETURN h.id AS id, h.name AS heritage, links
"""

# ── 5-3 Text2Cypher 보충 설명 ────────────────────────────────
SCHEMA_NOTES = """
[Heritage — 문화유산 노드]
- id는 원본 id(긴 문자열), no는 목록 번호(문자열). 사람이 말하는 번호는 no. name은 명칭(예: '경주 첨성대').
- era_raw는 시대 원문 표기, era_basis는 '원문'(원문에 시대 이름이 있음) 또는 '연대 추정'(연대만 있어 사람이 정함).
- latitude·longitude(위도·경도)와 location(point)이 있다. 거리는 point.distance(a.location, b.location)로 미터 단위. 좌표가 없는 유산은 location이 없으므로 location IS NOT NULL을 건다.
- bcode_name(분류 2단)과 mcode_name(분류 3단)은 원본 분류 값. 불교 관련 유산(사찰 건축·불상·불화·불교 공예)은
  bcode_name이 '불교조각'·'불교회화'·'불교공예'이거나, bcode_name='종교신앙'이면서 mcode_name='불교'인 유산이다.
- 개수는 유산 하나가 여러 경로로 잡힐 수 있으므로 count(DISTINCT h)로 센다.
- 이 그래프의 유산은 모두 경주 유산이다. '경주 유산 가운데…'처럼 질문에 '경주'가 나와도 name CONTAINS '경주'로 거르지 않는다(이름에 '경주'가 없는 유산이 빠진다).
  이름 조건은 '경주 첨성대'처럼 특정 유산을 찾을 때만 쓴다.

[종목·유형·시대]
- Designation.kind_name은 정식 이름 그대로 쓴다: '국보', '보물', '사적', '시도유형문화유산', '문화유산자료', '시도기념물' 등. ('시도유형'이 아니라 '시도유형문화유산')
- HeritageType.type_name은 세부 유형(탑·불상·장신구·고분 …), gcode_name은 큰 갈래('유적건조물'·'유물'·'기록유산' 등). '고대'·'기타'처럼 뜻이 넓은 유형 이름이 있다.
- Era.era_name은 '삼국시대', '신라시대', '통일신라시대', '고려시대', '조선시대', '근대' 여섯 개뿐이다('통일신라'가 아니라 '통일신라시대').
  시대를 알 수 없는 유산은 FROM_ERA 관계가 없다(약 114건). 시대 질문은 FROM_ERA가 있는 유산만 센다. 원문 글자로 거는 조건은 era_raw CONTAINS '…'.

[기관]
- Organization은 소유자와 관리기관이 같은 노드다. MANAGED_BY는 관리, OWNED_BY는 소유. '소유하거나 관리하는'이면 두 관계를 모두 본다(OWNED_BY|MANAGED_BY).
- 기관 이름이 여러 모양으로 나뉘어 있다('불국사', '불국사박물관', '대한불교조계종 불국사' …). 정확히 모르면 org_name CONTAINS를 쓴다.

[인물·사건·유적]
- MENTIONS_PERSON(Heritage → Person)은 설명문에 인물 이름이 나온다는 뜻이다. role_est는 규칙으로 추정한 역할('건립·창건', '완성', '유언', '능묘', '사건', '기록·문화', '언급'),
  role은 사람이 근거로 확정한 역할('고택', '별장', '유품')이며 3건에만 있고 대부분 비어 있다. evidence는 근거 문장. 한 유산·한 인물에 role_est가 둘 이상일 수 있다.
  인물은 사전에 있는 72명(신라 왕·장군·승려·의병 등)뿐이고, 이름은 '선덕여왕', '태종무열왕', '문무왕'처럼 왕호 그대로다. MENTIONS_PERSON에는 '의병' 역할이 없다.
- COMMEMORATES(Heritage → Person): 유산이 그 인물을 기린다(서원·사당·비·정자 등, 향사·추모·위패 등). '○○를 기리는 유산'은 이 관계.
- TOMB_OF(Heritage → Person): 유산이 그 인물의 무덤이다(이름이 '…릉'·'…묘').
- FOUNDED_BY(Heritage → Person): 그 인물이 건립을 시작했다(실제 지은 사람). COMPLETED_BY(Heritage → Person): 그 인물이 완성했다.
  '문무왕이 건립을 시작하고 신문왕이 완성한 ○○'은 한 유산에 FOUNDED_BY 문무왕과 COMPLETED_BY 신문왕이 함께 있는 것.
- REIGN_CONTEXT(Heritage 또는 Site → Person): 창건·건립·사건이 그 인물의 재위기에 있었다는 연결이다(창건한 사람이 아니라 창건 시기의 왕). kind는 '건립'·'창건'·'사건',
  year는 있을 때만 값이 있다. 절이 재위기에 창건됐으면 유산 줄에 더해 그 절(Site) 줄도 있다. 재위기는 선덕여왕(632~647)만 판정한다.
  '선덕여왕 재위기에 건립·창건된 유산'은 REIGN_CONTEXT의 kind IN ['건립', '창건'](사건은 제외)로 찾는다. 유산의 시대 칸(FROM_ERA)으로 다시 거르지 않는다.
- POSTHUMOUS_CONTEXT(Heritage → Person): 재위기도 무덤도 아닌 사후의 연결(유언 등). kind는 '유언'.
- PARTICIPATED_IN(Person → Event): 인물이 사건에 참여했다. role은 '의병', '순절·전사', '참전·공훈', area는 설명문에 적힌 활동지(거르는 조건이 아님), source_id는 근거 유산의 id.
  '의병으로 활동한 인물'은 이 관계로 찾고, 그 인물과 관련된 유산은 COMMEMORATES 또는 role이 있는 MENTIONS_PERSON으로 찾는다(인물을 거치므로 인물별로 묶을 수 있다).
- RELATED_EVENT(Heritage → Event): 유산 설명문에 그 사건이 나온다. Event.event_name은 '임진왜란', '정유재란', '병자호란', '비담의 난', '백제군 침입'.
- PART_OF_SITE는 출토지·사찰·지구·서원·향교·암자·왕릉·마을(경주향교, 옥산서원, 양동마을, 무열왕릉 등). Site.site_name은 '천마총', '감은사'처럼 사찰은 '…사'로 통일돼 있다('…사지' 아님). 한 유산이 유적 둘에 속할 수 있다.
  남산·낭산·대릉원 같은 넓은 지역과 지명(○○동)은 Site가 아니다 — 이런 질문은 유산 이름·설명문 글자 검색(h.name CONTAINS '남산')으로 푼다.
  '미추왕릉 지구'는 황남대총 등 무덤이 모인 지구로, 그 안에서 나온 유물은 '황남대총'(이름)과 '미추왕릉 지구'(지구) 두 유적에 모두 속한다.
- 석탑에서 발견된 유물은 같은 Site에 속한 유물(HeritageType.gcode_name = '유물')로 찾는다. 석탑은 gcode_name = '유적건조물'이고 이름에 '석탑'이 있다.
"""

# ── 5-3 Text2Cypher 예문 — 공통·역량 질문과 다른 질문으로, 질의 모양 세 가지(집계·거리·2단계)를 하나씩 ─────────────
EXAMPLES = [
    ("병자호란 때 순절하거나 전사한 인물별로, 그 인물을 기리는 유산의 명칭을 알려줘",
     """MATCH (p:Person:MP)-[:PARTICIPATED_IN {role: '순절·전사'}]->(:Event:MP {event_name: '병자호란'})
MATCH (h:Heritage:MP)-[:COMMEMORATES]->(p)
RETURN p.person_name AS 인물, collect(DISTINCT h.name) AS 유산 ORDER BY 인물 LIMIT 50"""),
    ("대릉원에서 직선거리 1km 안에 있는 사적은 무엇인가?",
     """MATCH (c:Heritage:MP) WHERE c.name CONTAINS '대릉원' AND c.location IS NOT NULL
MATCH (h:Heritage:MP)-[:HAS_DESIGNATION]->(:Designation:MP {kind_name: '사적'})
WHERE h <> c AND h.location IS NOT NULL AND point.distance(h.location, c.location) <= 1000
RETURN DISTINCT h.name AS 유산, round(point.distance(h.location, c.location)) AS 거리m ORDER BY 거리m LIMIT 50"""),
    ("시대별 유산 수가 가장 적은 시대는 어디이고, 그 시대의 유산은 무엇인가?",
     """MATCH (h:Heritage:MP)-[:FROM_ERA]->(e:Era:MP)
WITH e, count(h) AS n ORDER BY n ASC LIMIT 1
MATCH (x:Heritage:MP)-[:FROM_ERA]->(e)
RETURN e.era_name AS 시대, n AS 시대유산수, x.name AS 유산 ORDER BY 유산 LIMIT 50"""),
]


# ── 1-1 우리 조 역량 질문 5개 — 숨은 질문을 받은 뒤에는 고치지 않는다 ─────────────
# qtype: 질문 종류(집계 · 다중 홉 · 전역 · 국소 사실). expect: 답을 어디서 찾을지 + 기준값(금요일 '우리 판정'의 기준).
OUR_CQ = [
    {
        "id": "Q01",
        "qtype": "다중 홉",
        "question": "임진왜란·정유재란 때 의병으로 활동한 인물을 조명하는 특별전을 연다. 인물마다 관련된 유산은 무엇이며, 그 종목은 각각 무엇인가?",
        "expect": "Person -PARTICIPATED_IN{role:의병, 임진왜란·정유재란}→ Event, 그 인물을 Heritage -COMMEMORATES→ 또는 -MENTIONS_PERSON{role 확정}→ 로 잇고 종목은 HAS_DESIGNATION. 인물 7명·유산 10건: 김호(월암종택·고택) · 최계종(육의당·별장) · 최진립(최진립전적및유품·유품, 용산서원·신도비·정려비는 기림) · 최봉천(운암공부조묘) · 이방린(삼괴정) · 권복흥(단계서당) · 김석견(두산서당). 권응수·박의장은 참여 인물이지만 기리는 유산이 없음"
    },
    {
        "id": "Q02",
        "qtype": "다중 홉",
        "question": "신라 고분 출토 유물 특별전을 연다. 천마총·금관총·미추왕릉 지구에서 출토된 유물을 출토지별로 묶어 종목과 관리기관을 알려줘.",
        "expect": "Site(천마총·금관총·미추왕릉 지구) ← PART_OF_SITE ← Heritage(gcode_name=유물) → HAS_DESIGNATION, MANAGED_BY. 천마총 10건 · 금관총 2건 · 미추왕릉 지구 8건(황남대총 6·토우장식 장경호·계림로 보검), 모두 국립경주박물관 관리"
    },
    {
        "id": "Q03",
        "qtype": "집계",
        "question": "통일신라 특별전의 출품 협의 대상을 정리하려 한다. 시대가 통일신라인 유물(유형 분류 '유물')을 관리기관별로 묶어 종목별 건수와 합계를 알려 주고, 경주시가 아닌 기관이 관리하는 유물은 명칭도 알려줘.",
        "expect": "Era(통일신라시대) ← FROM_ERA ← Heritage(gcode_name=유물) → MANAGED_BY, HAS_DESIGNATION. 합계 25건: 경주시 15(보물 14·국보 1) · 국립경주박물관 7(보물 5·국보 2) · 불국사 2(국보 2) · 불국사박물관 1(국보 1). 경주시가 아닌 기관 관리 유물 10건의 명칭"
    },
    {
        "id": "Q04",
        "qtype": "다중 홉",
        "question": "문무왕이 건립을 시작하고 신문왕이 완성한 사찰을 주제로 호국 사찰 특별전을 연다. 그 사찰은 무엇이고, 사찰 석탑에서 발견된 유물은 무엇이며, 석탑과 유물은 각각 어느 기관이 관리하는가?",
        "expect": "Heritage -FOUNDED_BY→ 문무왕 ∩ -COMPLETED_BY→ 신문왕 → PART_OF_SITE 감은사 → 같은 Site의 석탑(343, 유적건조물, 관리 경주시)과 유물(사리장엄구 473, 관리 국립경주박물관)"
    },
    {
        "id": "Q05",
        "qtype": "국소 사실",
        "question": "신라 최초의 여왕 선덕여왕을 주제로 특별전을 연다. 선덕여왕 재위기 때 건립, 창건, 완성된 문화유산들에는 무엇이 있는지 알려줘.",
        "expect": "Heritage -REIGN_CONTEXT{kind:건립·창건}→ Person(선덕여왕). 11건: 분황사 모전석탑(330)·첨성대(331)·기림사 대적광전(2365)·기림사 소조비로자나삼불좌상(2420)·황룡사지(3230)·흥륜사지(3233)·기림사진남루(13713)·경주기림사소장유물(13776)·분황사지(18175)·분황사 당간지주(20516)·기림사 응진전(22284). 재위기에 창건된 절(Site)은 분황사·기림사·흥륜사"
    }
]
