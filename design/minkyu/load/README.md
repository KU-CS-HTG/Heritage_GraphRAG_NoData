# 정형 적재 — 김민규 안 (화요일 2절·3절)

| 파일 | 내용 |
|---|---|
| `structured_rows.py` | 노트북 2-1(행 만들기)·2-2(제약 목록)·2-3(TYPE_CYPHER·LOAD_CYPHER)의 코드. 노트북에 붙여 넣거나 import 해서 쓴다 |
| `run_local_test.py` | 위 코드를 스타터와 같은 `load()`·`make_unique()`로 내 Neo4j에 넣고, 공통 질문 C01·C02·C03·C05와 Q2·Q3 Cypher를 돌려 기준값과 비교 |
| `노트북_2절_3절_셀.md` | 2-1·2-2·2-3·3-1 셀에 그대로 덮어쓸 코드 4칸 + 기준값 + 적재 결과·설계 메모 |

## 터미널에서 돌리기 (저장소 루트에서)

```bash
pip install neo4j pandas python-dotenv
python design/minkyu/load/run_local_test.py --reset
```

- `_data/heritage_raw.json`과 `.env`(NEO4J_PASSWORD)는 저장소에 없으니 스타터 노트북과 같은 위치(저장소 루트)에 둔다.
- `--reset`은 MP 노드를 전부 지우고 다시 넣는다. 공용 DB면 빼고 돌린다(MERGE라 두 번 돌려도 결과 같음).

## 기대 결과
노드 669 · 관계 1959 (Site 48 = 고분 3·사찰 28·절터 17, Person(왕) 28, DATED_TO_REIGN 38) / C01 136건(보물 55·시도유형 29·자료 22·국보 17·사적 13) / C02 8건 / C03 12건 / C05 통일신라 99·탑 26 / Q2 천마총 10·금관총 2 / Q3 99건·표기 34종
