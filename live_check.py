"""실제 식약처 API로 기획서의 시나리오 1~6을 돌려 본다 (표준 라이브러리만 사용).

키는 환경 변수 DATA_GO_KR_SERVICE_KEY 에서만 읽는다. 결과는 live_out.json 에 저장하고 요약만 화면에 낸다.
"""
import asyncio
import json
import sys

from service import Yakchaengkim

S2 = [("노바스크정5밀리그람", "아침 식후 1정"), ("리피토정20밀리그램", "자기 전 1정"),
      ("다이아벡스정500밀리그램", "아침 저녁 식후 1정")]
S5 = [("노바스크정5밀리그람", "아침 식후 1정"), ("에어탈정", "아침 저녁 식후 1정"),
      ("타이레놀정500밀리그람", "아플 때 1정")]


async def run_list(y, pairs):
    found = [await y.find_drug(n) for n, _ in pairs]
    seqs = [f["item"]["item_seq"] for f in found if f.get("status") == "확정"]
    guides = [await y.drug_guide(s) for s in seqs]
    dur = await y.check_dur(seqs)
    sched = y.make_schedule([{"name": n, "when": w} for n, w in pairs])
    return {"find": found, "guides": guides, "dur": dur, "schedule": sched}


async def main():
    y = Yakchaengkim()
    if not y.client.configured:
        print("환경 변수 DATA_GO_KR_SERVICE_KEY 가 비어 있어요.")
        return 2
    out = {}
    f1 = await y.find_drug("타이레놀정500밀리그람")
    out["1_일반약"] = {"find": f1, "guide": await y.drug_guide(f1.get("item", {}).get("item_seq", ""))}
    out["2_처방약3개"] = await run_list(y, S2)
    out["3_짧은이름"] = await y.find_drug("타이레놀")
    out["4_없는약"] = await y.find_drug("약챙김가상정99")
    out["5_DUR포함"] = await run_list(y, S5)
    again = await run_list(Yakchaengkim(), S2)  # 새 클라이언트(캐시 없음)로 2번을 다시
    out["6_재실행_같음"] = again == out["2_처방약3개"]

    with open("live_out.json", "w", encoding="utf-8") as fp:
        json.dump(out, fp, ensure_ascii=False, indent=1)

    s2, s5 = out["2_처방약3개"], out["5_DUR포함"]
    print("1 일반약:", f1["status"], "|", out["1_일반약"]["guide"].get("basis"), "|", out["1_일반약"]["guide"].get("efficacy", "")[:60])
    print("2 처방약:", [f["status"] for f in s2["find"]], "| DUR:", s2["dur"]["status"], "| 복용표:", s2["schedule"]["status"])
    for g in s2["guides"]:
        print("   -", g.get("name"), "| 효능:", g.get("efficacy", "")[:40], "| 고령자:", g.get("elderly_caution", "")[:40], "| 요령:", g.get("usage_tips"))
    print(s2["schedule"]["table"])
    print("3 짧은 이름:", out["3_짧은이름"]["status"], out["3_짧은이름"].get("total"), "개, 첫 후보:", out["3_짧은이름"].get("candidates", [{}])[0].get("name"))
    print("4 없는 약:", out["4_없는약"]["status"])
    print("5 DUR:", s5["dur"]["status"], "| 효능군 중복:", [(d["group"], [x["drug"] for x in d["drugs"]]) for d in s5["dur"]["efficacy_duplicate"]],
          "| 노인주의:", [e["drug"] for e in s5["dur"]["elderly_caution"]], "| 병용금기:", s5["dur"]["combination_taboo"])
    print(s5["schedule"]["table"])
    print("6 재실행 결과 같음:", out["6_재실행_같음"])
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    sys.exit(asyncio.run(main()))
