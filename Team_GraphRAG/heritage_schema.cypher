// 경주 문화유산 스키마 v1 초안(클래스 8개) — heritage_ontology.ttl 기준 (역량 질문 5개)
// 실제 적재는 heritage_load.py가 한다(모든 노드에 MP 라벨, 제약·인덱스 이름은 mp_ 로 시작, Heritage의 키는 id = 원본 id). 이 파일은 설계 기록이며,
// 아래 제약·인덱스와 CQ 질의는 Neo4j에서 아직 돌려 보지 않았다. CQ 질의는 우리 노드만 잡도록 라벨에 :MP를 붙여 쓴다(4단계에서 맞춘다). 적재 뒤 CQ 질의 결과를 heritage_preprocess.py 점검 출력과 맞춰 본다.
CREATE CONSTRAINT heritage_key     IF NOT EXISTS FOR (n:Heritage)     REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT designation_key  IF NOT EXISTS FOR (n:Designation)  REQUIRE n.kind_name IS UNIQUE;
CREATE CONSTRAINT type_key         IF NOT EXISTS FOR (n:HeritageType) REQUIRE n.type_id IS UNIQUE;
CREATE CONSTRAINT organization_key IF NOT EXISTS FOR (n:Organization) REQUIRE n.org_id IS UNIQUE;
CREATE CONSTRAINT era_key          IF NOT EXISTS FOR (n:Era)          REQUIRE n.era_id IS UNIQUE;
CREATE CONSTRAINT site_key         IF NOT EXISTS FOR (n:Site)         REQUIRE n.site_id IS UNIQUE;
CREATE CONSTRAINT person_key       IF NOT EXISTS FOR (n:Person)       REQUIRE n.person_id IS UNIQUE;
CREATE CONSTRAINT event_key        IF NOT EXISTS FOR (n:Event)        REQUIRE n.event_id IS UNIQUE;
CREATE INDEX heritage_no     IF NOT EXISTS FOR (n:Heritage) ON (n.no);
CREATE INDEX person_name     IF NOT EXISTS FOR (n:Person) ON (n.person_name);
CREATE INDEX site_name       IF NOT EXISTS FOR (n:Site) ON (n.site_name);
CREATE INDEX organization_nm IF NOT EXISTS FOR (n:Organization) ON (n.org_name);

// ── 관계 (CSV → 관계)
// heritages.csv      kind_name → (Heritage)-[:HAS_DESIGNATION]->(Designation)
//                    type_id   → (Heritage)-[:OF_TYPE]->(HeritageType)
//                    org_id    → (Heritage)-[:MANAGED_BY]->(Organization)
//                    era_id    → (Heritage)-[:FROM_ERA]->(Era)            (비어 있으면 관계 없음)
// heritage_owner.csv → (Heritage)-[:OWNED_BY]->(Organization)            (소유자. 관리기관과 같은 이름이면 같은 노드)
// heritages.csv      latitude·longitude → 적재할 때 h.location = point({latitude: r.latitude, longitude: r.longitude}) 도 만든다(없으면 만들지 않음)
// heritage_site.csv  → (Heritage)-[:PART_OF_SITE {rule}]->(Site)
// heritage_person.csv→ (Heritage)-[:MENTIONS_PERSON {role, role_est, evidence}]->(Person)
//                      role: 근거로 확정한 역할(고택·유품·별장 3건만) · role_est: 규칙으로 추정한 세부 역할
// heritage_commemorates.csv → (Heritage)-[:COMMEMORATES {evidence}]->(Person)      (제향·추모·사당 등 기리는 대상)
// heritage_tomb_of.csv      → (Heritage)-[:TOMB_OF]->(Person)                      (능·묘의 주인)
// heritage_founded_by.csv   → (Heritage)-[:FOUNDED_BY {evidence}]->(Person)        (건립·창건 주체)
// heritage_completed_by.csv → (Heritage)-[:COMPLETED_BY {evidence}]->(Person)      (완성 주체)
// reign_context.csv         → (Heritage|Site)-[:REIGN_CONTEXT {kind, year, evidence}]->(Person)   (재위기에 일어난 일: kind 건립·창건·사건)
// heritage_posthumous.csv   → (Heritage)-[:POSTHUMOUS_CONTEXT {kind, evidence}]->(Person)         (사후 유언 관련, 이름은 제안)
// person_event.csv          → (Person)-[:PARTICIPATED_IN {role, area, evidence, source_id}]->(Event)
// heritage_event.csv        → (Heritage)-[:RELATED_EVENT {evidence}]->(Event)
// (설명문 조각·임베딩은 그래프에 넣지 않는다: 그래프 밖에서 검색하고 heritage_id로만 이 그래프와 잇는다)

// ── CQ 질의 (설계 기록용 초안. 실제로 실행·검증되는 최신 질의는 heritage_verify.py의 Q 사전에 있다 — 우리 노드만 잡도록 :MP 라벨을 붙였다)
// CQ1 임진왜란·정유재란 때 의병으로 활동한 인물과 관련된 유산
MATCH (p:Person)-[:PARTICIPATED_IN {role:'의병'}]->(e:Event)
WHERE e.event_name IN ['임진왜란','정유재란']
MATCH (h:Heritage)-[r:COMMEMORATES|MENTIONS_PERSON]->(p)
WHERE type(r) = 'COMMEMORATES' OR r.role IS NOT NULL
RETURN DISTINCT p.person_name AS person, h.no AS no, h.name AS name ORDER BY person, toInteger(h.no);

// CQ2 천마총·금관총 출토 유물 중 국립경주박물관 관리 유산 — 출토지별·유형별
MATCH (s:Site)<-[:PART_OF_SITE]-(h:Heritage)-[:MANAGED_BY]->(:Organization {org_name:'국립경주박물관'}),
      (h)-[:OF_TYPE]->(t:HeritageType {gcode_name:'유물'})
WHERE s.site_name IN ['천마총','금관총']
RETURN s.site_name AS site, t.type_name AS type, count(h) AS n, collect(h.name) AS heritages ORDER BY site, n DESC;

// CQ3 통일신라 시대 모든 문화유산을 종목별로 분류했을 때 종목별 문화유산 개수는?
MATCH (h:Heritage)-[:FROM_ERA]->(:Era {era_name:'통일신라시대'}), (h)-[:HAS_DESIGNATION]->(d:Designation)
RETURN d.kind_name AS designation, count(h) AS n ORDER BY n DESC;

// CQ3-b 같은 질문 — 연대 추정(롤백 대상)을 빼고 원문에 시대 이름이 있는 것만. 롤백하면 CQ3의 답이 이 값이 된다
MATCH (h:Heritage {era_basis:'원문'})-[:FROM_ERA]->(:Era {era_name:'통일신라시대'}), (h)-[:HAS_DESIGNATION]->(d:Designation)
RETURN d.kind_name AS designation, count(h) AS n ORDER BY n DESC;

// CQ3-c 참고: 원문 글자로 거는 조건 ('통일신라'가 포함된 원문)
MATCH (h:Heritage)-[:HAS_DESIGNATION]->(d:Designation) WHERE h.era_raw CONTAINS '통일신라'
RETURN d.kind_name AS designation, count(h) AS n ORDER BY n DESC;

// CQ4 문무왕이 건립을 시작하고 신문왕이 완성한 사찰 → 같은 Site의 석탑·유물 → 관리기관
MATCH (h:Heritage)-[:FOUNDED_BY]->(:Person {person_name:'문무왕'}),
      (h)-[:COMPLETED_BY]->(:Person {person_name:'신문왕'}),
      (h)-[:PART_OF_SITE]->(site:Site)
MATCH (tower:Heritage)-[:PART_OF_SITE]->(site) WHERE tower.name CONTAINS '석탑'
MATCH (relic:Heritage)-[:PART_OF_SITE]->(site), (relic)-[:OF_TYPE]->(:HeritageType {gcode_name:'유물'}), (relic)-[:MANAGED_BY]->(o:Organization)
RETURN DISTINCT site.site_name AS temple, tower.name AS tower, relic.name AS relic, o.org_name AS managed_by;

// CQ5 선덕여왕 재위기에 건립·창건된 유산 (Heritage와 Site 모두)
MATCH (x)-[r:REIGN_CONTEXT]->(:Person {person_name:'선덕여왕'})
WHERE r.kind IN ['건립','창건']
RETURN labels(x)[0] AS kind, coalesce(x.no, x.site_name) AS key, coalesce(x.name, x.site_name) AS name, r.kind AS rkind, r.year AS year, r.evidence AS evidence;

// ── GraphRAG 연결 예: 벡터 검색은 그래프 밖(heritage_emb.npy 내적, k=4)에서 하고, 나온 청크의 heritage_id로 이 그래프를 조회한다
// $ids = 검색된 청크들의 heritage_id 목록 (그래프에서는 Heritage.id 라는 이름으로 들어 있다)
MATCH (h:Heritage) WHERE h.id IN $ids
OPTIONAL MATCH (h)-[m:MENTIONS_PERSON]->(p:Person)
OPTIONAL MATCH (h)-[:HAS_DESIGNATION]->(d:Designation)
RETURN h.no AS no, h.name AS name, d.kind_name AS designation, collect(DISTINCT p.person_name + '(' + m.role_est + ')') AS persons;
