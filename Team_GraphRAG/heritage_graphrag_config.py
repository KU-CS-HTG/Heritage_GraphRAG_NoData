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
# 결과 열 이름(id · heritage · links)은 스타터가 쓰므로 그대로 둔다. links는 '관계 방향 대상(kind)' 문장 목록.
# TTL에서는 모든 라벨의 이름 칸이 name이다.
EXPAND_CYPHER = """
MATCH (h:Heritage:MP) WHERE h.id IN $ids
OPTIONAL MATCH (h)-[r]-(n:MP)
WITH h, r, n, CASE WHEN r IS NOT NULL AND startNode(r) = h THEN '→' ELSE '←' END AS dir
WITH h, collect(DISTINCT type(r) + ' ' + dir + ' ' + coalesce(n.name, n.id, '') +
        CASE WHEN r.kind IS NOT NULL THEN ' (' + r.kind + ')' ELSE '' END)[..20] AS links
RETURN h.id AS id, h.name AS heritage, links
"""

# ── 5-3 Text2Cypher 보충 설명 (TTL gyeongju_heritage_schema.ttl 기준) ──────────────
SCHEMA_NOTES = """
[Heritage — 문화유산 노드]
- id는 원본 id(긴 문자열), no는 목록 번호(문자열). 사람이 말하는 번호는 no. name은 명칭(예: '경주 첨성대'), displayName은 '경주 '를 뺀 이름, aliases는 한자 명칭, body는 설명문 원문.
- eraRaw는 시대 원문 표기, eraBasis는 시대를 어디서 얻었는지다 — '원문'(시대 칸에 시대명이 있음) · '연도 환산'(연도·세기만 있어 계산함) · '본문 기재'(현재 0건) · null(알 수 없음). '시대를 알 수 있는 것만'·시대의 근거를 묻는 질문은 eraBasis로 거른다.
  madeYear는 원문에 제작·건립 연도가 하나만 분명히 적힌 유산에만 있다(없는 유산이 대부분). '8세기'처럼 세기만 있으면 madeYear가 없으므로 eraRaw CONTAINS '8세기'로 푼다.
- 좌표는 lat(위도)·lon(경도)이고 없으면 null이다. 거리(미터)는 point.distance(point({latitude: a.lat, longitude: a.lon}), point({latitude: b.lat, longitude: b.lon})). 좌표가 없는 유산은 lat IS NOT NULL을 건다.
- 개수는 유산 하나가 여러 경로로 잡힐 수 있으므로 count(DISTINCT h)로 센다.
- 이 그래프의 유산은 모두 경주 유산이다. '경주 유산 가운데…'처럼 질문에 '경주'가 나와도 name CONTAINS '경주'로 거르지 않는다(이름에 '경주'가 없는 유산이 빠진다).
  이름 조건은 '경주 첨성대'처럼 특정 유산을 찾을 때만 쓴다.
- 인물·사건이 설명문에 스쳐 나오기만 한 경우를 잇는 관계는 없다. '○○와 관련된·언급된 유산'처럼 관계 종류를 정하지 않은 질문은 전용 관계(아래 [인물])와
  h.body CONTAINS '이름' OR h.name CONTAINS '이름'을 함께 본다. 두 낱말이 함께 언급된 유산은 h.body CONTAINS 둘 다로 찾는다.

[종목·유형·시대]
- Designation.name은 정식 이름 그대로 쓴다: '국보', '보물', '사적', '시도유형문화유산', '문화유산자료', '시도기념물' 등. ('시도유형'이 아니라 '시도유형문화유산')
- 유형은 Heritage의 속성 네 개다: g=1단(유물, 유적건조물, 기록유산, 자연유산, 등록문화유산), b=2단, m=3단, s=4단(없으면 null). 노드·OF_TYPE 관계는 없다.
  유형은 항상 이 네 속성으로 거른다. 같은 이름이 여러 단계에 있다(예: '무덤'은 b와 m에 모두 있다). 빈칸은 null이므로 '아님' 조건은 coalesce(h.s,'') <> '불상'으로 쓴다(그냥 <>를 쓰면 빈 유산이 빠진다).
  서로 다른 유산 두 개의 유형을 볼 때는 변수를 나눈다(탑 t.s='탑', 불상 b.b='불교조각'). 한 변수에 h.s='탑' AND h.s='불상'을 걸면 0건이다.
  질문의 말 → 조건: 유물 h.g='유물' · 건축·유적 h.g='유적건조물' · 무덤·고분 h.b='무덤'(이름의 릉·총·묘로 찾지 않는다) · 왕릉 h.m='왕실무덤' ·
  불교 관련 h.m='불교' OR h.b IN ['불교조각','불교회화','불교공예'] · 불상 h.b='불교조각' AND coalesce(h.s,'') IN ['불상','보살상',''] · 탑 h.s='탑'(이름에 '탑'이 있다고 탑은 아니다) · 유형별 세기 h.g 기준.
  b·m·s의 값 예: b=불교조각·불교회화·불교공예·종교신앙·무덤·전적류·가옥 …, m=불교·왕실무덤·무덤·석조·금속공예 …, s=탑·불상·보살상 ….
- Era.name은 '삼국', '신라', '통일신라', '고려', '조선', '근대' 여섯 개뿐이다('통일신라시대'가 아니라 '통일신라').
  시대를 알 수 없는 유산은 FROM_ERA 관계가 없다(약 114건). 시대 질문은 FROM_ERA가 있는 유산만 센다. 원문 글자로 거는 조건은 eraRaw CONTAINS '…'.

[기관]
- Organization은 소유자와 관리기관이 같은 노드다. MANAGED_BY는 관리, OWNED_BY는 소유. '소유하거나 관리하는'이면 두 관계를 모두 본다(OWNED_BY|MANAGED_BY).
- 기관 이름이 여러 모양으로 나뉘어 있다('불국사', '불국사박물관', '대한불교조계종 불국사' …). 정확히 모르면 name CONTAINS를 쓴다.

[인물·사건]
- Person.name은 '선덕여왕', '태종무열왕', '문무왕'처럼 왕호 그대로다. 인물은 사전에 있는 72명(신라 왕·장군·승려·의병 등)뿐이다. 왕에는 reignStart·reignEnd(재위 연도)가 있다.
- 인물과 유산의 관계(모두 Heritage → Person, 근거 문장은 r.evidence): COMMEMORATES(그 인물을 기리려고 세운 곳: 서원·사당·비), RELIC_OF(그 인물이 남긴 물건), RESIDENCE_OF(그 인물이 살았던 집·집터),
  TOMB_OF(그 인물의 무덤), FOUNDED_BY(그 인물이 건립을 시작했다), COMPLETED_BY(완성했다), POSTHUMOUS_CONTEXT(재위기도 무덤도 아닌 사후의 연결, kind '유언').
  '문무왕이 건립을 시작하고 신문왕이 완성한 ○○'은 한 유산에 FOUNDED_BY 문무왕과 COMPLETED_BY 신문왕이 함께 있는 것이다.
- REIGN_CONTEXT(Heritage 또는 Site → Person): 창건·건립·사건이 그 인물의 재위기에 있었다는 연결이다(창건한 사람이 아니라 창건 시기의 왕). kind는 '건립'·'창건'·'완성'·'사건', year는 있을 때만 값이 있다(완성은 완성·완공 연도, 건립·창건은 시작 연도 — 한 유산에 건립 행과 완성 행이 함께 있을 수 있다).
  절이 재위기에 창건됐으면 유산 줄에 더해 그 절(Site) 줄도 있다. 재위기는 선덕여왕(632~647)만 연결돼 있다.
  '선덕여왕 재위기에 건립·창건·완성된 유산'은 REIGN_CONTEXT의 kind IN ['건립', '창건', '완성'](사건은 제외)로 찾는다. '완성된 유산'만 묻으면 kind = '완성'만 본다. 유산의 시대 칸(FROM_ERA)으로 다시 거르지 않는다.
  COMPLETED_BY는 지은 사람과 완성한 사람이 다를 때 완성한 사람을 잇는다(감은사지: 문무왕 시작 → 신문왕 완성). COMPLETED_BY가 없다고 FOUNDED_BY 인물이 완성한 것은 아니다 — 재위기 질문은 COMPLETED_BY가 아니라 REIGN_CONTEXT로 푼다.
- PARTICIPATED_IN(Person → Event): 인물이 사건에 참여했다. role은 '의병', '순절·전사', '참전·공훈', area는 설명문에 적힌 활동지(거르는 조건이 아님), source_id는 근거 유산의 id.
  '의병으로 활동한 인물'은 이 관계로 찾고, 그 인물과 관련된 유산은 COMMEMORATES|RELIC_OF|RESIDENCE_OF|FOUNDED_BY로 찾는다(인물을 거치므로 인물별로 묶을 수 있다).
- RELATED_EVENT(Heritage → Event): 유산 설명문에 그 사건이 나온다. Event.name은 '임진왜란', '정유재란', '병자호란', '비담의 난', '백제군 침입'. 임진왜란 때의 '피해·재건'을 따로 담은 관계는 없다.

[장소 — Site]
- Site.name은 '천마총', '감은사'처럼 사찰은 '…사'로 통일돼 있다('…사지' 아님). 같은 곳은 노드 하나다(월지·안압지·동궁과 월지는 '동궁과 월지'). 서원·향교·암자·왕릉·마을(경주향교, 옥산서원, 양동마을, 무열왕릉 등)과 '미추왕릉 지구', '동궁과 월지'도 Site다.
  남산·낭산 같은 넓은 지역과 지명(○○동)은 Site가 아니다(대릉원은 '경주 대릉원 일원'이 곧 그 장소라 Site다) — 이런 질문은 유산 이름·설명문 글자 검색(h.name CONTAINS '남산')으로 푼다.
- 유산과 Site의 관계는 하나만 있다(처음 걸린 규칙 하나). REPRESENTS_SITE: 유산 이름이 곧 그 장소다(경주 감은사지 → 감은사, 경주 대릉원 일원 → 대릉원, 경주 미추왕릉 → 미추왕릉 지구; 대표 22건). PART_OF_SITE: 장소 안에 있는 유산(감은사지 동·서 삼층석탑 → 감은사, 기림사삼층석탑 → 기림사; 관계 속성 basis).
  질문에 따라 쓰는 관계가 다르다(대표 유산과 딸린 유산을 섞지 않는다):
  · 장소 안에 있는 유산(목록·개수·종목별: '감은사에 속한 유산') → PART_OF_SITE만. 대표 유산(경주 감은사지)은 결과에 넣지 않는다.
  · 장소 자체의 정보(종목·관리기관·시대: '감은사의 종목') → REPRESENTS_SITE만. 그 유산의 HAS_DESIGNATION·MANAGED_BY·FROM_ERA를 본다. Site 노드에는 name뿐이다.
  · 장소를 거쳐 건너가기('감은사지 → 감은사 ← 석탑') → 출발 쪽은 [:PART_OF_SITE|REPRESENTS_SITE], 도착 쪽은 PART_OF_SITE만(출발한 대표 유산이 결과에 되돌아오지 않게).
  소유·관리를 묻는 질문은 Site가 아니라 (:Organization)과 OWNED_BY·MANAGED_BY로 찾는다.
  EXCAVATED_FROM: 유물이 무덤·지구·월지에서 출토됐다(관계 속성 findspotRaw, part, evidence). 황남대총 유물은 '황남대총'과 '미추왕릉 지구' 두 곳에서 출토된 것으로 잡힌다.
  유물의 출토지를 묻는 질문은 EXCAVATED_FROM을 쓴다(PART_OF_SITE와 겹치지 않는다).
- FOUND_IN(Heritage → Heritage): 유물이 그 석탑 안에서 발견됐다(감은사지 서 삼층석탑 사리장엄구 → 경주 감은사지 동·서 삼층석탑). '석탑에서 발견된 유물'은 이 관계(relic)-[:FOUND_IN]->(tower)로 찾는다.
  석탑은 h.s='탑'(또는 h.g='유적건조물'이고 이름에 '석탑')이다. 유물 이름에 다른 유산 이름이 들어 있으면(경주 원성왕릉 석상 및 석주일괄 → 경주 원성왕릉) 그 유산으로 FOUND_IN이 걸려 있고, 이런 유물에는 Site 관계(PART_OF_SITE 등)가 따로 없다.
"""

# ── 5-3 Text2Cypher 예문 — 공통·역량 질문과 다른 질문으로, 질의 모양 세 가지(집계·거리·2단계)를 하나씩 ─────────────
EXAMPLES = [
    ("병자호란 때 순절하거나 전사한 인물별로, 그 인물을 기리는 유산의 명칭을 알려줘",
     """MATCH (p:Person:MP)-[:PARTICIPATED_IN {role: '순절·전사'}]->(:Event:MP {name: '병자호란'})
MATCH (h:Heritage:MP)-[:COMMEMORATES]->(p)
RETURN p.name AS 인물, collect(DISTINCT h.name) AS 유산 ORDER BY 인물 LIMIT 50"""),
    ("대릉원에서 직선거리 1km 안에 있는 사적은 무엇인가?",
     """MATCH (c:Heritage:MP) WHERE c.name CONTAINS '대릉원' AND c.lat IS NOT NULL
MATCH (h:Heritage:MP)-[:HAS_DESIGNATION]->(:Designation:MP {name: '사적'})
WHERE h <> c AND h.lat IS NOT NULL
  AND point.distance(point({latitude: h.lat, longitude: h.lon}), point({latitude: c.lat, longitude: c.lon})) <= 1000
RETURN DISTINCT h.name AS 유산, round(point.distance(point({latitude: h.lat, longitude: h.lon}), point({latitude: c.lat, longitude: c.lon}))) AS 거리m ORDER BY 거리m LIMIT 50"""),
    ("시대별 유산 수가 가장 적은 시대는 어디이고, 그 시대의 유산은 무엇인가?",
     """MATCH (h:Heritage:MP)-[:FROM_ERA]->(e:Era:MP)
WITH e, count(h) AS n ORDER BY n ASC LIMIT 1
MATCH (x:Heritage:MP)-[:FROM_ERA]->(e)
RETURN e.name AS 시대, n AS 시대유산수, x.name AS 유산 ORDER BY 유산 LIMIT 50"""),
]


# ── 1-1 우리 조 역량 질문 5개 — 숨은 질문을 받은 뒤에는 고치지 않는다 ─────────────
# qtype: 질문 종류(집계 · 다중 홉 · 전역 · 국소 사실). expect: 답을 어디서 찾을지 + 기준값(금요일 '우리 판정'의 기준).
OUR_CQ = [
    {
        "id": "Q01",
        "qtype": "다중 홉",
        "question": "임진왜란·정유재란 때 의병으로 활동한 인물을 조명하는 특별전을 연다. 인물마다 관련된 유산은 무엇이며, 그 종목은 각각 무엇인가?",
        "expect": "Person -PARTICIPATED_IN{role:의병, 임진왜란·정유재란}→ Event, 그 인물을 Heritage -COMMEMORATES|RELIC_OF|RESIDENCE_OF|FOUNDED_BY→ 로 잇고 종목은 HAS_DESIGNATION. 인물 7명·유산 11건: 김호(월암종택·살았던 집) · 최계종(육의당·세운 별장) · 최진립(충의당·살았던 집, 최진립전적및유품·유품, 용산서원·신도비·정려비·기림) · 최봉천(운암공부조묘) · 이방린(삼괴정) · 권복흥(단계서당) · 김석견(두산서당). 권응수·박의장은 참여 인물이지만 연결된 유산이 없음"
    },
    {
        "id": "Q02",
        "qtype": "다중 홉",
        "question": "신라 고분 출토 유물 특별전을 연다. 천마총·금관총·미추왕릉 지구에서 출토된 유물을 출토지별로 묶어 종목과 관리기관을 알려줘.",
        "expect": "Heritage(유물) -EXCAVATED_FROM→ Site(천마총·금관총·미추왕릉 지구), HAS_DESIGNATION, MANAGED_BY. 천마총 10건 · 금관총 2건 · 미추왕릉 지구 8건(황남대총 6·토우장식 장경호·계림로 보검), 모두 국립경주박물관 관리"
    },
    {
        "id": "Q03",
        "qtype": "집계",
        "question": "통일신라 특별전의 출품 협의 대상을 정리하려 한다. 시대가 통일신라인 유물(유형 분류 '유물')을 관리기관별로 묶어 종목별 건수와 합계를 알려 주고, 경주시가 아닌 기관이 관리하는 유물은 명칭도 알려줘.",
        "expect": "Era(통일신라) ← FROM_ERA ← Heritage(h.g='유물') → MANAGED_BY, HAS_DESIGNATION. 합계 25건: 경주시 15(보물 14·국보 1) · 국립경주박물관 7(보물 5·국보 2) · 불국사 2(국보 2) · 불국사박물관 1(국보 1). 경주시가 아닌 기관 관리 유물 10건의 명칭(이 중 안압지 출토 금동판 불상 일괄은 eraBasis '연대 추정')"
    },
    {
        "id": "Q04",
        "qtype": "다중 홉",
        "question": "문무왕이 건립을 시작하고 신문왕이 완성한 사찰을 주제로 호국 사찰 특별전을 연다. 그 사찰은 무엇이고, 사찰 석탑에서 발견된 유물은 무엇이며, 석탑과 유물은 각각 어느 기관이 관리하는가?",
        "expect": "Heritage -FOUNDED_BY→ 문무왕 ∩ -COMPLETED_BY→ 신문왕 → REPRESENTS_SITE 감은사 ← PART_OF_SITE ← 석탑(343, 관리 경주시) ← FOUND_IN ← 유물(사리장엄구 473, 관리 국립경주박물관)"
    },
    {
        "id": "Q05",
        "qtype": "국소 사실",
        "question": "신라 최초의 여왕 선덕여왕을 주제로 특별전을 연다. 선덕여왕 재위기 때 건립, 창건, 완성된 문화유산들에는 무엇이 있는지 알려줘.",
        "expect": "Heritage -REIGN_CONTEXT{kind:건립·창건·완성}→ Person(선덕여왕). 11건(황룡사지는 건립 643·완성 645 두 행): 분황사 모전석탑(330)·첨성대(331)·기림사 대적광전(2365)·기림사 소조비로자나삼불좌상(2420)·황룡사지(3230)·흥륜사지(3233)·기림사진남루(13713)·경주기림사소장유물(13776)·분황사지(18175)·분황사 당간지주(20516)·기림사 응진전(22284). 재위기에 창건된 절(Site)은 분황사·기림사·흥륜사"
    }
]
