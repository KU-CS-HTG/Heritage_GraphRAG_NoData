"""5단계 — GraphRAG 조정: 스타터 노트북의 ✏️ 칸 세 개를 이 파일 하나로 관리한다
  EXPAND_CYPHER  (노트북 5-2)  벡터가 찾은 유산 id에서 우리 그래프로 넓히는 질의
  SCHEMA_NOTES   (노트북 5-3)  Text2Cypher에 주는 보충 설명 — 스키마만 보고는 알 수 없는 값의 뜻·규칙
  EXAMPLES       (노트북 5-3)  Text2Cypher 예문(질문, Cypher) 3개 이하
  OUR_CQ         (노트북 1-1)  우리 조 역량 질문 5개와 기대 답(README 3장의 질문·기준값과 같다)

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
- MENTIONS_PERSON은 설명문에 인물 이름이 나온다는 뜻이며, role_est는 추정한 역할: '건립·창건', '완성', '유언', '능묘', '사건', '기록·문화', '언급'.
  한 유산·한 인물에 역할이 둘 이상일 수 있다. evidence는 근거 문장. 인물은 사전에 있는 사람(신라 왕·장군·승려·의병 등 72명)만 있고, 이름은 '선덕여왕', '태종무열왕', '문무왕'처럼 왕호 그대로다.
- RELATED_EVENT는 같은 문장에 인물과 사건이 함께 나온 유산과 사건을 잇고, role_est는 '의병', '순절·전사', '참전·공훈'. Event.event_name은 '임진왜란', '정유재란', '병자호란'.
- PART_OF_SITE는 출토지·사찰. Site.site_name은 '천마총', '감은사'처럼 사찰은 '…사'로 통일돼 있다('…사지' 아님).
- MENTIONS_HERITAGE는 한 유산의 설명문에 다른 유산 이름이 통째로 나온다는 뜻(방향: 언급하는 유산 → 언급된 유산, 예: 사리장엄구 → 석탑).
"""

# ── 5-3 Text2Cypher 예문 — 공통·역량 질문과 다른 질문으로, 질의 모양 세 가지(집계·거리·2단계)를 하나씩 ─────────────
EXAMPLES = [
    ("국립경주박물관이 관리하는 유산을 유형의 큰 갈래(유물·유적건조물 등)별로 세어 줘",
     """MATCH (h:Heritage:MP)-[:MANAGED_BY]->(:Organization:MP {org_name: '국립경주박물관'}), (h)-[:OF_TYPE]->(t:HeritageType:MP)
RETURN t.gcode_name AS 큰갈래, count(DISTINCT h) AS 건수 ORDER BY 건수 DESC LIMIT 50"""),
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
# expect: 답을 어디서 찾을지 + 기준값(금요일 '우리 판정'의 기준). 질문 문장은 README 3장과 같다.
OUR_CQ = [
    {"id": "Q01",
     "question": "임진왜란·정유재란 때 경주에서 의병으로 활동한 인물을 조명하는 특별전을 연다. 관련된 경주의 유산은 무엇이고 모두 몇 건인가?",
     "expect": "Heritage -RELATED_EVENT{role_est:의병}→ Event(임진왜란·정유재란), 인물은 MENTIONS_PERSON{role_est:의병}. 8건: 4836, 7738, 7743, 7755, 10727, 13819, 13939, 14045"},
    {"id": "Q02",
     "question": "천마총·금관총 출토 유물 중 국립경주박물관이 관리하는 유산은 무엇이며, 출토지별·유형별로 몇 건인가?",
     "expect": "Site(천마총·금관총) ← PART_OF_SITE ← Heritage → MANAGED_BY 국립경주박물관, OF_TYPE(gcode_name=유물). 천마총 10(장신구 7·동물화 1·석공예 1·청동용구 1), 금관총 2(장신구 2)"},
    {"id": "Q03",
     "question": "통일신라 시대 모든 문화유산을 종목별로 분류했을 때 종목별 문화유산 개수는 각각 몇 개인가?",
     "expect": "Era(통일신라시대) ← FROM_ERA ← Heritage → HAS_DESIGNATION. 합계 102건: 보물 43·사적 34·국보 18·시도유형문화유산 5·문화유산자료 2 (연대 추정 3건 제외 시 99건)"},
    {"id": "Q04",
     "question": "문무왕이 건립을 시작하고 신문왕이 완성한 사찰은 무엇인가? 그 사찰 석탑에서 발견된 유물과 그 관리기관은 무엇인가?",
     "expect": "MENTIONS_PERSON{건립·창건}문무왕 ∩ {완성}신문왕 → PART_OF_SITE 감은사 → 석탑(343) ← MENTIONS_HERITAGE ← 사리장엄구(473) → MANAGED_BY 국립경주박물관"},
    {"id": "Q05",
     "question": "선덕여왕 특별전을 연다. 선덕여왕과 관련된 유산은 무엇이고 모두 몇 건이며, 각 유산이 선덕여왕과 어떻게 연결되는가?",
     "expect": "Heritage -MENTIONS_PERSON{role_est, evidence}→ Person(선덕여왕). 20건: 건립·창건 11, 능묘 3, 유언 2, 언급 2, 사건 2, 기록·문화 1 (역할 관계 합 21, 한 유산이 역할 둘)"},
]
