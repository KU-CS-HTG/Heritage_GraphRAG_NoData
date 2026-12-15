// 김민규 안 — 역량 질문 5 + 공통 질문 5 Cypher (적재 뒤 그대로 돌릴 것)

// Q1 임진왜란·정유재란 의병 인물과 관련된 유산 (답은 유산만. 인물은 다리)
MATCH (e:Event)<-[:PARTICIPATED_IN {role:'의병'}]-(p:Person)<-[:FOUNDED_BY|COMMEMORATES|TOMB_OF]-(h:Heritage)
WHERE e.name IN ['임진왜란','정유재란']
RETURN DISTINCT h.name AS 유산, collect(DISTINCT p.name) AS 인물 ORDER BY 유산;

// Q2 천마총·금관총 출토 + 국립경주박물관 관리 → 출토지별·유형별 건수
MATCH (s:Site)<-[:EXCAVATED_FROM]-(h:Heritage)-[:MANAGED_BY]->(:Organization {name:'국립경주박물관'}),
      (h)-[:OF_TYPE]->(t:HeritageType)
WHERE s.name IN ['천마총','금관총']
RETURN s.name AS 출토지, t.name AS 유형, count(h) AS 건수, collect(h.name) AS 유산 ORDER BY 출토지, 건수 DESC;

// Q3-a 시대 원문에 '통일신라' 포함 → 원문 표기별·종목별 건수
MATCH (h:Heritage)-[:HAS_DESIGNATION]->(d:Designation) WHERE h.era_raw CONTAINS '통일신라'
RETURN h.era_raw AS 시대표기, d.name AS 종목, count(h) AS 건수 ORDER BY 건수 DESC;
// Q3-b 전체 건수
MATCH (h:Heritage) WHERE h.era_raw CONTAINS '통일신라' RETURN count(h) AS 전체건수;

// Q4 문무왕 시작·신문왕 완성 사찰 → 그 사찰의 석탑에서 나온 유물 → 관리기관
MATCH (temple:Heritage)-[:FOUNDED_BY]->(:Person {name:'문무왕'}), (temple)-[:COMPLETED_BY]->(:Person {name:'신문왕'})
MATCH (relic:Heritage)-[:PART_OF]->(tower:Heritage)-[:PART_OF]->(temple), (relic)-[:MANAGED_BY]->(o:Organization)
RETURN temple.name AS 사찰, tower.name AS 석탑, relic.name AS 유물, o.name AS 관리기관;

// Q5 선덕여왕 재위기 사건·업적 관련 유산 + 연결 방식
MATCH (h:Heritage)-[r:FOUNDED_BY|TOMB_OF]->(k:Person {name:'선덕여왕'})
RETURN h.name AS 유산, type(r) AS 연결, r.evidence AS 근거
UNION
MATCH (h:Heritage)-[r:RELATED_EVENT]->(e:Event), (k:Person {name:'선덕여왕'})
WHERE k.reign_start <= e.year <= k.reign_end
RETURN h.name AS 유산, '재위기 사건 ' + e.name AS 연결, r.evidence AS 근거;

// C01 불교 관련 유산 건수·종목별 (유형 계층 타기)
MATCH (h:Heritage)-[:OF_TYPE]->(:HeritageType)-[:SUB_TYPE_OF*0..3]->(t:HeritageType)
WHERE t.name IN ['불교','불교조각','불교회화','불교공예']
WITH DISTINCT h MATCH (h)-[:HAS_DESIGNATION]->(d:Designation)
RETURN d.name AS 종목, count(h) AS 건수 ORDER BY 건수 DESC;

// C02 불국사가 소유하거나 관리하는 국보
MATCH (h:Heritage)-[:OWNED_BY|MANAGED_BY]->(o:Organization), (h)-[:HAS_DESIGNATION]->(:Designation {name:'국보'})
WHERE o.name CONTAINS '불국사'
RETURN DISTINCT h.name AS 유산;

// C03 첨성대 500m 안 유산
MATCH (c:Heritage {name:'경주 첨성대'}), (h:Heritage)
WHERE h <> c AND h.location IS NOT NULL AND point.distance(c.location, h.location) <= 500
RETURN h.name AS 유산, round(point.distance(c.location, h.location)) AS 거리m ORDER BY 거리m;

// C04 김유신 관련 유산과 종목 (다섯 관계 전부)
MATCH (h:Heritage)-[r:FOUNDED_BY|COMPLETED_BY|TOMB_OF|COMMEMORATES|MENTIONS]->(:Person {name:'김유신'}),
      (h)-[:HAS_DESIGNATION]->(d:Designation)
RETURN h.name AS 유산, d.name AS 종목, type(r) AS 연결;

// C05 가장 많은 시대와 그 시대의 주된 유형
MATCH (h:Heritage)-[:FROM_ERA]->(e:Era)
WITH e, count(h) AS n ORDER BY n DESC LIMIT 1
MATCH (h:Heritage)-[:FROM_ERA]->(e), (h)-[:OF_TYPE]->(t:HeritageType)
RETURN e.name AS 시대, n AS 건수, t.name AS 유형, count(h) AS 유형건수 ORDER BY 유형건수 DESC LIMIT 5;
