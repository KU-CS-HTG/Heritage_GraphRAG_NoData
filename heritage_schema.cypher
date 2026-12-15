// 경주 문화유산 스키마 v1 초안 — heritage_ontology.ttl 기준 (역량 질문 5개)
// 아래 제약·인덱스와 CQ 질의는 Neo4j에서 아직 돌려 보지 않았다. 적재 뒤 CQ 질의 결과를 heritage_preprocess.py 점검 출력과 맞춰 본다.
CREATE CONSTRAINT heritage_key     IF NOT EXISTS FOR (n:Heritage)     REQUIRE n.heritage_id IS UNIQUE;
CREATE CONSTRAINT designation_key  IF NOT EXISTS FOR (n:Designation)  REQUIRE n.kind_name IS UNIQUE;
CREATE CONSTRAINT type_key         IF NOT EXISTS FOR (n:HeritageType) REQUIRE n.type_id IS UNIQUE;
CREATE CONSTRAINT organization_key IF NOT EXISTS FOR (n:Organization) REQUIRE n.org_id IS UNIQUE;
CREATE CONSTRAINT era_key          IF NOT EXISTS FOR (n:Era)          REQUIRE n.era_id IS UNIQUE;
CREATE CONSTRAINT site_key         IF NOT EXISTS FOR (n:Site)         REQUIRE n.site_id IS UNIQUE;
CREATE CONSTRAINT person_key       IF NOT EXISTS FOR (n:Person)       REQUIRE n.person_id IS UNIQUE;
CREATE CONSTRAINT event_key        IF NOT EXISTS FOR (n:Event)        REQUIRE n.event_id IS UNIQUE;
CREATE CONSTRAINT activity_key     IF NOT EXISTS FOR (n:Activity)     REQUIRE n.activity_id IS UNIQUE;
CREATE CONSTRAINT chunk_key        IF NOT EXISTS FOR (n:Chunk)        REQUIRE n.chunk_id IS UNIQUE;
// 임베딩 벡터 인덱스 — Neo4j 5.11 이상. BGE-M3 1024차원, 정규화되어 있어 코사인 = 내적. (아직 적재해 돌려 보지 않았다)
CREATE VECTOR INDEX chunk_embedding IF NOT EXISTS FOR (c:Chunk) ON (c.embedding)
  OPTIONS {indexConfig: {`vector.dimensions`: 1024, `vector.similarity_function`: 'cosine'}};
CREATE INDEX heritage_no     IF NOT EXISTS FOR (n:Heritage) ON (n.no);
CREATE INDEX person_name     IF NOT EXISTS FOR (n:Person) ON (n.person_name);
CREATE INDEX site_name       IF NOT EXISTS FOR (n:Site) ON (n.site_name);
CREATE INDEX organization_nm IF NOT EXISTS FOR (n:Organization) ON (n.org_name);

// ── 관계 (CSV → 관계)
// heritages.csv      kind_name → (Heritage)-[:HAS_DESIGNATION]->(Designation)
//                    type_id   → (Heritage)-[:OF_TYPE]->(HeritageType)
//                    org_id    → (Heritage)-[:MANAGED_BY]->(Organization)
//                    era_id    → (Heritage)-[:FROM_ERA]->(Era)            (비어 있으면 관계 없음)
// heritage_site.csv  → (Heritage)-[:PART_OF_SITE {rule}]->(Site)
// heritage_person.csv→ (Heritage)-[:MENTIONS_PERSON {role_est, in_name, evidence}]->(Person)
// heritage_ref.csv   → (Heritage)-[:MENTIONS_HERITAGE]->(Heritage)
// chunks.csv         → (Chunk {chunk_id, chunk_order, text, emb_row, embedding})-[:CHUNK_OF]->(Heritage)
//                      embedding은 CSV에 없다: 적재할 때 heritage_emb.npy의 emb_row번째 줄을 읽어 넣는다
// person_event.csv   → (Activity {activity_id, role_est, evidence})-[:IN_HERITAGE]->(Heritage),
//                      (Activity)-[:BY_PERSON]->(Person), (Activity)-[:DURING_EVENT]->(Event)

// ── CQ 질의
// CQ1 임진왜란·정유재란 때 의병으로 활동한 인물과 관련된 유산
MATCH (a:Activity {role_est:'의병'})-[:DURING_EVENT]->(e:Event), (a)-[:IN_HERITAGE]->(h:Heritage), (a)-[:BY_PERSON]->(p:Person)
WHERE e.event_name IN ['임진왜란','정유재란']
RETURN h.no AS no, h.name AS name, collect(DISTINCT p.person_name) AS persons ORDER BY toInteger(h.no);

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

// CQ4 문무왕이 건립을 시작하고 신문왕이 완성한 사찰 → 그 사찰의 석탑에서 발견된 유물 → 관리기관
MATCH (h:Heritage)-[:MENTIONS_PERSON {role_est:'건립·창건'}]->(:Person {person_name:'문무왕'}),
      (h)-[:MENTIONS_PERSON {role_est:'완성'}]->(:Person {person_name:'신문왕'}),
      (h)-[:PART_OF_SITE]->(site:Site)
MATCH (tower:Heritage)-[:PART_OF_SITE]->(site) WHERE tower.name CONTAINS '석탑'
MATCH (relic:Heritage)-[:MENTIONS_HERITAGE]->(tower), (relic)-[:OF_TYPE]->(:HeritageType {gcode_name:'유물'}), (relic)-[:MANAGED_BY]->(o:Organization)
RETURN DISTINCT site.site_name AS temple, tower.name AS tower, relic.name AS relic, o.org_name AS managed_by;

// CQ5 선덕여왕 특별전 — 선덕여왕이 나오는 유산과 연결 방식(역할)·근거 문장
MATCH (h:Heritage)-[m:MENTIONS_PERSON]->(:Person {person_name:'선덕여왕'})
RETURN h.no AS no, h.name AS name, m.role_est AS role, m.evidence AS evidence ORDER BY toInteger(h.no);

// ── 검색 예 (GraphRAG): 질문 임베딩으로 비슷한 조각을 찾고, 조각의 유산에서 관계를 따라간다
// $q_emb = 질문을 BGE-M3로 임베딩한 1024개 숫자
CALL db.index.vector.queryNodes('chunk_embedding', 5, $q_emb) YIELD node AS c, score
MATCH (c)-[:CHUNK_OF]->(h:Heritage)
OPTIONAL MATCH (h)-[m:MENTIONS_PERSON]->(p:Person)
RETURN h.no AS no, h.name AS name, c.text AS chunk, score, collect(DISTINCT p.person_name) AS persons ORDER BY score DESC;
