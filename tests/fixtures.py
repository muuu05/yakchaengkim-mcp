"""실제 응답 구조를 따라 만든 시험용 가짜 식약처 API (값은 12/3 실제 조회에서 본 것을 줄여 옮김)."""
from __future__ import annotations

import json
import urllib.parse


def doc(title: str, kind: str, articles: list[tuple[str, list[str]]]) -> str:
    parts = [f'<DOC title="{title}" type="{kind}"><SECTION title="">']
    for art_title, paras in articles:
        if paras:
            ps = "".join(f'<PARAGRAPH tagName="p" textIndent="" marginLeft=""><![CDATA[{p}]]></PARAGRAPH>' for p in paras)
            parts.append(f'<ARTICLE title="{art_title}">{ps}</ARTICLE>')
        else:
            parts.append(f'<ARTICLE title="{art_title}" />')
    parts.append("</SECTION></DOC>")
    return "".join(parts)


def permit(seq, name, company, kind, ingr):
    return {"ITEM_SEQ": seq, "ITEM_NAME": name, "ENTP_NAME": company, "SPCLTY_PBLC": kind,
            "ITEM_INGR_NAME": ingr, "CANCEL_NAME": "정상", "CANCEL_DATE": None}


TYLENOL_ROWS = [
    permit("202005623", "어린이타이레놀산160밀리그램(아세트아미노펜)", "켄뷰코리아판매유한회사", "일반의약품", "Acetaminophen Granules"),
    permit("202106092", "타이레놀정500밀리그람(아세트아미노펜)", "켄뷰코리아판매유한회사", "일반의약품", "Acetaminophen"),
    permit("202106954", "타이레놀콜드-에스정", "켄뷰코리아판매유한회사", "일반의약품", "Acetaminophen/Chlorpheniramine"),
    permit("202200407", "타이레놀8시간이알서방정(아세트아미노펜)", "켄뷰코리아판매유한회사", "일반의약품", "Acetaminophen"),
    permit("202200525", "어린이타이레놀현탁액(아세트아미노펜)", "켄뷰코리아판매유한회사", "일반의약품", "Acetaminophen Micronized"),
    permit("202200658", "우먼스타이레놀정", "켄뷰코리아판매유한회사", "일반의약품", "Acetaminophen/Pamabrom"),
    permit("202201300", "타이레놀산500밀리그램(아세트아미노펜)", "켄뷰코리아판매유한회사", "일반의약품", "Acetaminophen Granules"),
]
NORVASC5 = permit("200610660", "노바스크정5밀리그람(암로디핀베실산염)", "비아트리스코리아(주)", "전문의약품", "Amlodipine Besylate")
LIPITOR20 = permit("200410085", "리피토정20밀리그램(아토르바스타틴칼슘삼수화물)", "비아트리스코리아(주)", "전문의약품", "Atorvastatin")
DIABEX500 = permit("198500321", "다이아벡스정500밀리그램(메트포르민염산염)", "(주)대웅제약", "전문의약품", "Metformin Hydrochloride")
AIRTAL = permit("199400486", "에어탈정(아세클로페낙)", "(주)대웅제약", "전문의약품", "Aceclofenac")

PERMIT_LIST = {
    "타이레놀": TYLENOL_ROWS,
    "타이레놀정": [r for r in TYLENOL_ROWS if r["ITEM_NAME"].startswith("타이레놀정")],
    "타이레놀정500밀리그람": [TYLENOL_ROWS[1]],
    "노바스크정5밀리그람": [NORVASC5],
    "리피토정20밀리그램": [LIPITOR20],
    "다이아벡스정500밀리그램": [DIABEX500],
    "에어탈": [AIRTAL],
    "에어탈정": [AIRTAL],
}

DETAIL = {
    "202106092": {**TYLENOL_ROWS[1], "ETC_OTC_CODE": "일반의약품",
                  "EE_DOC_DATA": doc("효능효과", "EE", [("1. 주효능·효과", ["감기로 인한 발열 및 동통(통증), 두통"])]),
                  "UD_DOC_DATA": doc("용법용량", "UD", [("", ["만 12세 이상 소아 및 성인: 1회 1~2정씩 1일 3-4회"])]),
                  "NB_DOC_DATA": doc("사용상의주의사항", "NB", [("1. 경고", ["1) 매일 세 잔 이상 정기적 음주자는 상의할 것"])])},
    "200610660": {**NORVASC5, "ETC_OTC_CODE": "전문의약품",
                  "EE_DOC_DATA": doc("효능효과", "EE", [
                      ("1. 고혈압, 관상동맥의 고정폐쇄(안정형협심증) 또는 관상혈관계의 혈관경련과 혈관수축(이형협심증)에 의한 심근성허혈증", []),
                      ("2. 최근 혈관조영술로 관상동맥심질환이 확인된 환자의", ["-협심증으로 인한 입원의 위험성 감소"])]),
                  "UD_DOC_DATA": doc("용법용량", "UD", [("", ["&lt;성인&gt;", "암로디핀으로서 1일 1회 5mg을 경구투여하며 환자의 반응에 따라 1일 최고 10 mg까지 증량할 수 있다."])]),
                  "NB_DOC_DATA": doc("사용상의주의사항", "NB", [
                      ("1. 다음 환자에게는 투여하지 말 것", ["1) 이 약 또는 디히드로피리딘계 약물에 과민반응"]),
                      ("8. 고령자에 대한 투여", ["일반적인 용량을 투여하는 것이 권장된다."])])},
    "200410085": {**LIPITOR20, "ETC_OTC_CODE": "전문의약품",
                  "EE_DOC_DATA": doc("효능효과", "EE", [("", ["&nbsp;"]), ("1. 다음의 심장혈관 질환에 대한 위험성감소", ["심근경색증에 대한 위험성 감소"])]),
                  "UD_DOC_DATA": doc("용법용량", "UD", [("아토르바스타틴을 투여전 및 투여중인 환자는 표준 콜레스테롤 저하식을 하여야 하며, 하루 중 아무 때나 음식물과 상관없이 투약할 수 있다.", []),
                                                       ("1. 고지혈증", ["권장 초회 용량은 1일 1회 10 mg"])]),
                  "NB_DOC_DATA": doc("사용상의주의사항", "NB", [("9. 고령자에 대한 투여", ["고령자는 이 약 관련 근육병 및 횡문근 융해의 위험 인자이다."])])},
    "198500321": {**DIABEX500, "ETC_OTC_CODE": "전문의약품",
                  "EE_DOC_DATA": doc("효능효과", "EE", [("", ["식이요법 및 운동요법을 통해 혈당 조절이 충분치 않은 제2형 당뇨병 환자의 치료."])]),
                  "UD_DOC_DATA": doc("용법용량", "UD", [("", ["성인", "1일 2～3회, 1회 500mg을 식사와 함께 투약한다."])]),
                  "NB_DOC_DATA": doc("사용상의주의사항", "NB", [("10. 고령자에 대한 투여", ["고령자는 정기적으로 신기능을 모니터링 해야 한다."])])},
    "199400486": {**AIRTAL, "ETC_OTC_CODE": "전문의약품",
                  "EE_DOC_DATA": doc("효능효과", "EE", [("", ["류마티스관절염, 골관절염(퇴행관절염), 치통, 요통"])]),
                  "UD_DOC_DATA": doc("용법용량", "UD", [("", ["○ 성인 : 아세클로페낙으로서 1회 100 mg을 12시간마다 1일 2회 복용한다. 이 약은 씹거나 부수지 말고 그대로 복용한다."])]),
                  "NB_DOC_DATA": doc("사용상의주의사항", "NB", [("9. 고령자에 대한 투여", ["고령자에서 위장관 출혈과 천공 발생 빈도가 증가한다."])])},
}

EASY = {
    "202106092": {"itemSeq": "202106092", "itemName": "타이레놀정500밀리그람(아세트아미노펜)",
                  "efcyQesitm": "이 약은 감기로 인한 발열 및 동통(통증), 두통에 사용합니다.",
                  "useMethodQesitm": "만 12세 이상 소아 및 성인은 1회 1~2정씩, 1일 3~4회(4~6시간 마다) 필요시 복용합니다.",
                  "atpnWarnQesitm": "매일 세 잔 이상 정기적 음주자가 이 약을 복용할 때는 의사 또는 약사와 상의하십시오.",
                  "atpnQesitm": "12세 미만의 소아는 이 약을 복용하지 마십시오.", "intrcQesitm": "와파린을 복용하는 환자는 상의하십시오.",
                  "seQesitm": "구역, 구토가 나타나는 경우 복용을 즉각 중지하십시오.", "depositMethodQesitm": "실온에서 보관하십시오."},
}

DUR_COMBO = {
    "199400486": [{"ITEM_SEQ": "199400486", "ITEM_NAME": "에어탈정(아세클로페낙)", "MIXTURE_ITEM_SEQ": "201000001",
                   "MIXTURE_ITEM_NAME": "케토라신정(케토롤락트로메타민)", "PROHBT_CONTENT": "중증의 위장관계 이상반응"}],
    "200410085": [{"ITEM_SEQ": "200410085", "ITEM_NAME": "리피토정20밀리그램", "MIXTURE_ITEM_SEQ": "209900001",
                   "MIXTURE_ITEM_NAME": "니조랄정(케토코나졸)", "PROHBT_CONTENT": "근육병증"}],
}
DUR_ELDERLY = {"199400486": [{"ITEM_SEQ": "199400486", "ITEM_NAME": "에어탈정(아세클로페낙)", "PROHBT_CONTENT": None}]}
DUR_EFFICACY = {
    "202106092": [{"ITEM_SEQ": "202106092", "EFFECT_NAME": "해열진통소염제", "SERS_NAME": "아닐리드계 해열진통제"}],
    "199400486": [{"ITEM_SEQ": "199400486", "EFFECT_NAME": "해열진통소염제", "SERS_NAME": "비스테로이드성 소염제"}],
    "200610660": [{"ITEM_SEQ": "200610660", "EFFECT_NAME": "혈압강하작용의약품", "SERS_NAME": "CCB:Dihydro pyridines "}],
    "200410085": [{"ITEM_SEQ": "200410085", "EFFECT_NAME": "지질저하제", "SERS_NAME": "HMG-CoA 환원효소 저해제"}],
}

CALLS: list[tuple[str, dict]] = []


def _resp(rows: list[dict], wrap_item: bool = False) -> bytes:
    items = [{"item": r} for r in rows] if wrap_item else rows
    return json.dumps({"header": {"resultCode": "00", "resultMsg": "NORMAL SERVICE."},
                       "body": {"totalCount": len(rows), "items": items}}, ensure_ascii=False).encode("utf-8")


def fake_fetch(url: str, timeout: float) -> tuple[int, bytes]:
    parsed = urllib.parse.urlparse(url)
    q = {k: v[0] for k, v in urllib.parse.parse_qs(parsed.query).items()}
    op = parsed.path.rsplit("/", 1)[-1]
    CALLS.append((op, q))
    if not (q.get("serviceKey") or q.get("ServiceKey")):
        return 401, b"Unauthorized"
    if op == "getDrugPrdtPrmsnInq08":
        return 200, _resp(PERMIT_LIST.get(q.get("item_name", ""), []))
    if op == "getDrugPrdtPrmsnDtlInq08":
        row = DETAIL.get(q.get("item_seq", ""))
        return 200, _resp([row] if row else [])
    if op == "getDrbEasyDrugList":
        row = EASY.get(q.get("itemSeq", ""))
        return 200, _resp([row] if row else [])
    table = {"getUsjntTabooInfoList03": DUR_COMBO, "getOdsnAtentInfoList03": DUR_ELDERLY,
             "getEfcyDplctInfoList03": DUR_EFFICACY}.get(op)
    if table is not None:
        return 200, _resp(table.get(q.get("itemSeq", ""), []), wrap_item=True)
    return 404, b""
