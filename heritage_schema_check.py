"""스키마 점검 — heritage_ontology.ttl을 kg_helpers로 읽어 coverage·매핑·CSV 칸 이름 일치를 본다.
실행: python heritage_schema_check.py [전처리 출력 폴더(기본 out)]   (먼저 heritage_preprocess.py를 돌려 CSV를 만든다)
필요한 패키지: rdflib, owlrl, pandas
"""
import csv, sys
from pathlib import Path
from kg_helpers import *

HERE = Path(__file__).parent
O = Path(sys.argv[1] if len(sys.argv) > 1 else HERE / "out")
onto, TXT = load_ontology(str(HERE / "heritage_ontology.ttl"))
class_diagram(onto)
needs={
 "Q01":["kg:Person","kg:Event","kg:Heritage","kg:participatedIn","kg:commemorates","kg:mentionsPerson","kg:hasDesignation","kg:Designation","kg:kindName","kg:personName","kg:eventName","kg:name"],
 "Q02":["kg:Heritage","kg:Site","kg:partOfSite","kg:siteName","kg:managedBy","kg:Organization","kg:orgName","kg:ofType","kg:HeritageType","kg:gcodeName","kg:hasDesignation","kg:Designation","kg:kindName"],
 "Q03":["kg:Heritage","kg:fromEra","kg:Era","kg:eraName","kg:ofType","kg:HeritageType","kg:gcodeName","kg:managedBy","kg:Organization","kg:orgName","kg:hasDesignation","kg:Designation","kg:kindName","kg:eraBasis","kg:eraRaw"],
 "Q04":["kg:Heritage","kg:foundedBy","kg:completedBy","kg:Person","kg:personName","kg:partOfSite","kg:Site","kg:siteName","kg:name","kg:ofType","kg:gcodeName","kg:managedBy","kg:Organization","kg:orgName"],
 "Q05":["kg:Heritage","kg:Site","kg:reignContext","kg:posthumousContext","kg:tombOf","kg:relatedEvent","kg:Event","kg:Person","kg:personName","kg:no","kg:name"],
 "C01":["kg:Heritage","kg:bcodeName","kg:mcodeName","kg:hasDesignation","kg:Designation","kg:kindName","kg:name"],
 "C02":["kg:Heritage","kg:ownedBy","kg:managedBy","kg:Organization","kg:orgName","kg:hasDesignation","kg:Designation","kg:kindName","kg:name"],
 "C03":["kg:Heritage","kg:latitude","kg:longitude","kg:name"],
 "C05":["kg:Heritage","kg:fromEra","kg:Era","kg:eraName","kg:ofType","kg:HeritageType","kg:typeName","kg:gcodeName"],
 "키":["kg:heritageId","kg:kindName","kg:typeId","kg:orgId","kg:eraId","kg:siteId","kg:personId","kg:eventId","kg:overview"],
}
missing,unused=coverage(onto,needs)
KEYS={"Heritage":"heritage_id","Designation":"kind_name","HeritageType":"type_id","Organization":"org_id","Era":"era_id","Site":"site_id","Person":"person_id","Event":"event_id"}
REL={"MENTIONS_PERSON":["role","evidence"],"COMMEMORATES":["evidence"],"FOUNDED_BY":["evidence"],"COMPLETED_BY":["evidence"],"REIGN_CONTEXT":["kind","year","evidence"],"POSTHUMOUS_CONTEXT":["kind","evidence"],"PARTICIPATED_IN":["role","area","evidence","source_id"],"RELATED_EVENT":["evidence"],"PART_OF_SITE":["rule"]}
schema=schema_from_ontology(onto,KEYS,rel_props=REL)
mapping_table(schema); print(); print("매핑 안 된 것:",schema["not_mapped"] or "없음")
CSV={"Heritage":"heritages","Designation":"kinds","HeritageType":"types","Organization":"organizations","Era":"eras","Site":"sites","Person":"persons","Event":"events"}
FK={"Heritage":{"kind_name","type_id","org_id","era_id"}}
NOT_IN_CSV={}
ok=True
for lb,f in CSV.items():
    cols=next(csv.reader(open(O / f'{f}.csv', encoding='utf-8-sig')))
    props=set(schema["labels"][lb]["props"])-NOT_IN_CSV.get(lb,set()); fk=FK.get(lb,set())
    a=[c for c in cols if c not in props and not (c in fk and c!=KEYS[lb])]; b=sorted(props-set(cols))
    ok&=not a and not b; print('✅' if not a and not b else '⚠️',lb,f,a,b)
print('일치' if ok else '불일치')
print(schema['rels'][:3])
