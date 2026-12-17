"""노트북이 저장한 결과 파일(결과/{TEAM}_common.json · {TEAM}_cq.json)을 기준값과 대조한다.
실행:  python heritage_check_results.py [결과 폴더(기본 결과)] [TEAM(기본 1조)]

보는 것
  1) 답 속에 기준값(건수·유산 이름·종목 등)이 모두 들어 있는가 — 글자 대조라 휴리스틱이다. ⚠️이면 답을 직접 읽어 본다
  2) LLM이 만든 Cypher에 금지 조건이 없는가 — C05에서 name CONTAINS '경주' 필터(5-3 노트로 금지한 것)
  3) 실행 상태 — cypher_error가 비었는지, tries(몇 번 만에 성공했나, 3이면 불안정), cypher_rows
기준값은 README 3장 · heritage_baseline.py 결과(로컬 실행값)와 같다. 이 스크립트는 파일만 읽으므로 DB·LLM이 필요 없다.
"""
import json
import re
import sys
from pathlib import Path

# id → 답에 모두 들어 있어야 하는 낱말
EXPECT = {
    "C01": ["136", "55", "29", "22", "17", "13", "보물", "시도유형문화유산", "문화유산자료", "국보", "사적"],
    "C02": ["다보탑", "삼층석탑", "청운교", "연화교", "금동비로자나불", "금동아미타", "석굴암", "사리장엄구"],
    "C03": ["동부 사적지대", "내물왕릉", "계림", "대릉원", "대성전", "명륜당", "동무", "숭혜전", "석빙고", "월성", "최부자댁", "경주향교"],
    "C04": ["원원사지 동·서 삼층석탑", "선덕여왕릉", "김유신묘", "명활성", "천관사지", "재매정", "서악서원", "원원사지", "보물", "사적", "시도기념물"],
    "C05": ["통일신라", "탑", "26", "re:불상[^0-9]{0,8}15"],      # 최다 시대, 최다 유형과 그 건수, 불상 15건(연대 추정 포함 기준). 're:'는 정규식
    "Q01": ["김호", "최계종", "최진립", "최봉천", "이방린", "권복흥", "김석견",
            "월암종택", "육의당", "충의당", "최진립전적및유품", "용산서원", "신도비", "정려비", "운암공부조묘", "삼괴정", "단계서당", "두산서당",
            "국가민속문화유산", "시도유형문화유산", "시도기념물", "문화유산자료"],
    "Q02": ["천마총", "금관총", "미추왕릉", "국립경주박물관", "국보", "보물",
            "장니 천마도", "천마총 금관", "관모", "금관총 금관 및 금제 관식", "천마총 유리잔", "환두대도", "자루솥",
            "황남대총 남분 금목걸이", "토우장식 장경호", "계림로 보검", "황남대총 북분 은제 관식", "황남대총 북분 금제 고배",
            "금은제 그릇", "은제 팔뚝가리개", "금팔찌 및 금반지"],
    "Q03": ["25", "경주시", "국립경주박물관", "불국사", "불국사박물관", "합계",
            "금동비로자나불좌상", "금동아미타여래좌상", "백률사 금동약사여래입상", "성덕대왕신종", "불국사 삼층석탑 사리장엄구",
            "감은사지 서 삼층석탑 사리장엄구", "청동 옻칠 발걸이", "안압지 출토 금동판 불상 일괄", "월지 금동초심지가위", "도기 연유인화문 항아리 일괄"],
    "Q04": ["감은사", "경주 감은사지 동·서 삼층석탑", "경주시", "사리장엄구", "국립경주박물관"],
    "Q05": ["분황사 모전석탑", "첨성대", "기림사 대적광전", "소조비로자나삼불좌상", "황룡사지", "흥륜사지", "기림사진남루",
            "기림사소장유물", "분황사지", "당간지주", "응진전"],
}
# id → (질의에 있으면 안 되는 패턴, 이유)
FORBIDDEN = {
    "C05": (re.compile(r"CONTAINS\s*'경주'"), "이름의 '경주'로 거르면 이름에 '경주'가 없는 유산이 빠진다(5-3 노트로 금지함)"),
}
# id → 기대하는 cypher_rows 범위 (너무 다르면 질의가 다른 걸 센 것)
ROWS = {"C01": (5, 5), "C02": (8, 8), "C03": (12, 12), "C04": (8, 8)}
# id → 답에 나오면 안 되는 낱말(선덕여왕 재위기 건립·창건·완성이 아닌 유산 — 능묘·언급·사건·유언 역할)
ABSENT = {"Q05": ["진덕여왕릉", "보리사마애석불", "경주 부산성", "경주 명활성", "경주능지탑지"]}


def main(folder: str, team: str) -> None:
    summary = []
    for tag in ("common", "cq"):
        path = Path(folder) / f"{team}_{tag}.json"
        if not path.exists():
            print(f"(없음) {path}")
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        print(f"\n══ {path.name} — 그래프 노드 {data['stats']['노드']} · 관계 {data['stats']['관계']}")
        for r in data["results"]:
            qid, ans, cy = r["id"], r["answer"], r["cypher"]
            problems = []
            miss = [w for w in EXPECT.get(qid, [])
                    if not (re.search(w[3:], ans) if w.startswith("re:") else w in ans)]
            if miss:
                problems.append(f"답에 없는 기준 낱말 {miss}")
            if qid in FORBIDDEN and FORBIDDEN[qid][0].search(cy):
                problems.append(f"금지 조건 사용: {FORBIDDEN[qid][1]}")
            if r["cypher_error"]:
                problems.append(f"Cypher 오류: {r['cypher_error'][:80]}")
            extra = [w for w in ABSENT.get(qid, []) if w in ans]
            if extra:
                problems.append(f"답에 있으면 안 되는 낱말 {extra}")
            lo_hi = ROWS.get(qid)
            if lo_hi and not (lo_hi[0] <= r["cypher_rows"] <= lo_hi[1]):
                problems.append(f"cypher_rows {r['cypher_rows']} (기대 {lo_hi[0]}~{lo_hi[1]})")
            mark = "✅" if not problems else "⚠️"
            note = " · tries 3(불안정)" if r["tries"] >= 3 else ""
            print(f"{mark} {qid} [{r.get('qtype', '')}] rows {r['cypher_rows']} · tries {r['tries']}{note}")
            for p in problems:
                print(f"     - {p}")
            summary.append((qid, mark))
        # 질의 확인용: 질문별 Cypher를 접어서 한 줄로 보여 준다
        print("   ── 만든 Cypher")
        for r in data["results"]:
            one_line = re.sub(r"\s+", " ", r["cypher"])
            print(f"   {r['id']}: {one_line[:230]}")
    print("\n요약: " + " · ".join(f"{q} {m}" for q, m in summary))
    print("⚠️ 이면 답을 직접 읽어 보고, 맞으면 6-2 셀의 JUDGE에 '맞음'으로 적는다. 글자 대조라 다른 표현으로 맞게 답했을 수도 있다.")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "결과", sys.argv[2] if len(sys.argv) > 2 else "1조")
