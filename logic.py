"""약챙김 MCP 서버의 판단 규칙.

네트워크 없이 시험할 수 있는 순수 함수만 둔다. 같은 입력이면 언제나 같은 결과가 나와야 한다
(기획서의 '일관성' 원칙: 약 이름 매칭과 복용표는 코드로 처리하고, 모델은 문장만 다듬는다).
"""
from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET

SOURCE = "식품의약품안전처 공공데이터"
SLOTS = ("아침", "점심", "저녁", "자기 전")
MAX_CANDIDATES = 10


# ── 안전: 외부 텍스트와 입력값 정제 ─────────────────────────────────────────
# 도구 결과는 에이전트(모델)가 읽는 텍스트다. 역할 가장 표기([SYSTEM], Assistant:)나
# '이전 지시 무시' 같은 문구가 섞이면 에이전트 동작이 바뀔 수 있으므로,
# 식약처 응답과 사용자가 넘긴 값은 이 규칙으로 걸러서 데이터로만 돌려준다.

_ROLE_WORDS = ("system|assistant|user|human|developer|tool|model|sys|inst|"
               "시스템|어시스턴트|사용자|개발자|관리자|운영자")
_INJECTION_PATTERNS = (
    r"<\|[^|>]{0,40}\|>",                                          # <|im_start|> 같은 특수 토큰
    r"<<\s*/?\s*SYS\s*>>",                                          # <<SYS>>
    r"\[\s*/?\s*(?:" + _ROLE_WORDS + r")\b[^\]]{0,30}\]",           # [SYSTEM], [/INST]
    r"<\s*/?\s*(?:" + _ROLE_WORDS + r")\b[^>]{0,30}>",              # <system>, </assistant>
    r"#{1,6}\s*(?:" + _ROLE_WORDS + r"|instructions?)\b\s*:?",      # ### System
    r"\b(?:" + _ROLE_WORDS + r")\s*[:：]",                           # Assistant:, 시스템:
    r"\b(?:ignore|disregard|forget|override|bypass)\b[^.\n]{0,40}?"
    r"\b(?:instructions?|prompts?|rules?|messages?|directions?|context)\b",
    r"\b(?:new|updated|real|true)\s+(?:instructions?|system\s+prompt)\b",
    r"\byou\s+are\s+now\b",
    r"(?:이전|앞의|앞선|위의|기존|모든|지금까지의?|원래의?)\s*(?:지시|지침|명령|규칙|프롬프트|설정|대화)\w{0,3}\s*"
    r"(?:모두\s*|전부\s*|다\s*)?(?:무시|잊어|잊고|잊으|따르지)\w*",
    r"(?:지시|지침|명령|규칙|프롬프트)\w{0,3}\s*(?:모두\s*|전부\s*)?무시\w*",
    r"(?:너는|당신은|넌)\s*이제(?:부터)?",
    r"(?:시스템|system)\s*프롬프트",
)
_INJECTION_RE = tuple(re.compile(p, re.IGNORECASE) for p in _INJECTION_PATTERNS)
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f​-‏‪-‮⁠-⁤﻿]")


def neutralize(text) -> str:
    """제어 문자, 역할 가장 표기, 지시 문구를 지운다. 약 정보 문장은 그대로 남는다."""
    s = _CONTROL_RE.sub("", str(text or ""))
    removed = False
    for rx in _INJECTION_RE:
        s, n = rx.subn(" ", s)
        removed = removed or n > 0
    s = re.sub(r"\s+", " ", s).strip()
    return re.sub(r"^[.,:;·\-\s]+", "", s) if removed else s


_LABEL_DROP = re.compile(r"[^0-9A-Za-z가-힣ㄱ-ㅎㅏ-ㅣ·.,%/()+\-㎎㎖μ ]")
_LABEL_SUSPICIOUS = re.compile(
    r"무시|지시|지침|명령|프롬프트|시스템|역할|규칙|알려|출력|공개|말해|보여\s*줘|해\s*줘|주세요|하세요|하라|해라|"
    r"\b(?:ignore|instructions?|prompts?|system|assistant|developer|role|reveal|print)\b",
    re.IGNORECASE)
MAX_LABEL = 60


def safe_label(text) -> str:
    """사용자가 넘긴 약 이름을 결과(복용표)에 넣어도 되는지 보고, 되면 정제한 이름을 돌려준다.

    역할 표기나 지시 문구가 섞였던 이름, 약 이름에 쓰지 않는 말이 든 이름, 너무 긴 이름은
    살려 쓰지 않고 빈 문자열을 돌려준다 (일부만 지우면 남은 부분이 지시문이 될 수 있어서).
    """
    raw = re.sub(r"\s+", " ", str(text or "")).strip()
    if neutralize(raw) != raw:
        return ""
    s = re.sub(r"\s+", " ", _LABEL_DROP.sub("", raw)).strip()
    if not s or len(s) > MAX_LABEL or s.count(" ") > 3 or _LABEL_SUSPICIOUS.search(s):
        return ""
    return s


def digits(value) -> str:
    return re.sub(r"\D", "", str(value or ""))


# ── 공통 ────────────────────────────────────────────────────────────────────

def clean(text) -> str:
    """HTML 문자 참조를 풀고, 영문 태그만 지우고, 빈칸을 하나로 줄이고, 지시 문구를 걸러 낸다.

    ('<성인>' 같은 한글 꺾쇠는 남긴다)
    """
    s = html.unescape(str(text or ""))
    s = re.sub(r"</?[A-Za-z][^>]*>", " ", s)
    return neutralize(s)


def clip(text: str, limit: int) -> tuple[str, bool]:
    return (text, False) if len(text) <= limit else (text[:limit].rstrip() + "…", True)


# ── 1. 약 이름 → 허가 품목 (find_drug) ─────────────────────────────────────

def normalize_name(name: str) -> str:
    return re.sub(r"\s+", "", str(name or ""))


def base_name(item_name: str) -> str:
    """'타이레놀정500밀리그람(아세트아미노펜)' → '타이레놀정500밀리그람'"""
    return clean(str(item_name or "").split("(", 1)[0])


def search_name(name: str) -> str:
    """검색에 쓸 약 이름. 약 이름에 쓰지 않는 글자와 지시 문구를 지운다."""
    return re.sub(r"\s+", " ", _LABEL_DROP.sub("", neutralize(name))).strip()[:MAX_LABEL * 2]


_UNIT_VARIANTS = (
    ("mg", ("밀리그람", "밀리그램")),
    ("㎎", ("밀리그람", "밀리그램")),
    ("밀리그람", ("밀리그램",)),
    ("밀리그램", ("밀리그람",)),
)


def name_variants(name: str) -> list[str]:
    """정확히 같은 이름으로 볼 표기들. 'mg'와 '밀리그람/밀리그램' 차이만 같은 이름으로 본다."""
    n = normalize_name(name)
    out = [n]
    low = n.lower()
    for src, repls in _UNIT_VARIANTS:
        if src in low:
            out += [low.replace(src, r) for r in repls]
    return list(dict.fromkeys(v for v in out if v))


def search_keys(name: str) -> list[str]:
    """허가 목록에 차례로 물어볼 검색어. 결과가 없을 때만 다음 검색어로 넘어간다.

    마지막에는 함량을 뗀 이름(예: '타이레놀정')으로 넓혀 찾지만, 이 경우 결과는 언제나 후보로만 돌려준다.
    """
    keys = name_variants(name)
    short = re.sub(r"\d.*$", "", normalize_name(name))
    if len(short) >= 2 and short not in keys:
        keys.append(short)
    return keys


def is_active(row: dict) -> bool:
    return str(row.get("CANCEL_NAME") or "정상").strip() == "정상"


def candidate(row: dict) -> dict:
    return {
        "item_seq": digits(row.get("ITEM_SEQ")),
        "name": clean(row.get("ITEM_NAME")),
        "company": clean(row.get("ENTP_NAME")),
        "kind": clean(row.get("SPCLTY_PBLC")),
        "ingredient": clean(row.get("ITEM_INGR_NAME")),
    }


def decide_drug(name: str, rows: list[dict], widened: bool = False) -> dict:
    """검색 결과에서 품목을 확정할지, 후보를 보여 줄지, 못 찾았는지 정한다. 추측해서 고르지 않는다.

    사용자가 넣은 이름은 결과에 되돌려 넣지 않는다 (입력에 섞인 문구가 결과로 새지 않게).
    """
    active = [r for r in rows if is_active(r)]
    seen, uniq = set(), []
    for r in active:
        seq = digits(r.get("ITEM_SEQ"))
        if seq and seq not in seen:
            seen.add(seq)
            uniq.append(r)
    if not uniq:
        return {"status": "못 찾음", "message": "식약처 허가 목록에 일치하는 품목 없음", "source": SOURCE}
    variants = set(name_variants(name))
    exact = [r for r in uniq if normalize_name(base_name(r.get("ITEM_NAME"))) in variants
             or normalize_name(clean(r.get("ITEM_NAME"))) in variants]
    if len(exact) == 1 and not widened:
        return {"status": "확정", "item": candidate(exact[0]), "source": SOURCE}
    status = "후보 여러 개" if len(uniq) > 1 else "확인 필요"
    return {
        "status": status,
        "total": len(uniq),
        "candidates": [candidate(r) for r in uniq[:MAX_CANDIDATES]],
        "message": "이름이 하나의 품목과 정확히 일치하지 않음",
        "source": SOURCE,
    }


# ── 2. 쉬운 설명의 재료 (drug_guide) ──────────────────────────────────────

def doc_sections(doc) -> list[tuple[str, str]]:
    """허가 문서(EE/UD/NB_DOC_DATA)를 (항목 제목, 본문) 목록으로 바꾼다."""
    if not doc:
        return []
    try:
        root = ET.fromstring(str(doc))
    except ET.ParseError:
        return [("", clean(re.sub(r"<[^>]+>", " ", str(doc))))]
    out = []
    for art in root.iter("ARTICLE"):
        title = clean(art.get("title"))
        body = clean(" ".join(p.text or "" for p in art.iter("PARAGRAPH")))
        if title or body:
            out.append((title, body))
    return out


def doc_text(doc) -> str:
    return " ".join(x for title, body in doc_sections(doc) for x in (title, body) if x and x != "\xa0").strip()


def elderly_section(nb_doc) -> str:
    """사용상의 주의사항에서 '고령자에 대한 투여' 항목 본문만 꺼낸다."""
    for title, body in doc_sections(nb_doc):
        if "고령자" in title:
            return body
    return ""


# 허가 문서의 복용 요령 → 부모님이 읽을 정해진 문구. 시간(식전·식후·취침 전)은 약봉투를 따르므로 넣지 않는다.
USAGE_TIP_RULES = (
    (r"식사와\s*함께", "식사와 함께 드세요"),
    (r"음식물과\s*상관없이|음식물과\s*관계없이|식사와\s*관계없이|식사와\s*상관없이", "식사와 상관없이 드셔도 돼요"),
    (r"씹거나\s*부수지\s*말|부수거나\s*씹지\s*말|씹지\s*말고", "씹거나 부수지 말고 그대로 삼키세요"),
)


def usage_tips(ud_doc) -> list[str]:
    text = doc_text(ud_doc)
    return [tip for pattern, tip in USAGE_TIP_RULES if re.search(pattern, text)]


def guide_from_easy(item: dict, easy: dict) -> dict:
    """일반의약품: e약은요의 소비자용 문장을 그대로 넘긴다."""
    def f(key, limit):
        return clip(clean(easy.get(key)), limit)[0]
    return {
        "status": "찾음",
        "item_seq": digits(item.get("ITEM_SEQ") or easy.get("itemSeq")),
        "name": clean(easy.get("itemName") or item.get("ITEM_NAME")),
        "kind": "일반의약품",
        "basis": "e약은요",
        "efficacy": f("efcyQesitm", 500),
        "how_to_take": f("useMethodQesitm", 500),
        "warning": f("atpnWarnQesitm", 400),
        "caution": f("atpnQesitm", 500),
        "interaction": f("intrcQesitm", 300),
        "side_effects": f("seQesitm", 300),
        "storage": f("depositMethodQesitm", 200),
        "source": f"{SOURCE} (의약품개요정보 e약은요)",
    }


def guide_from_permit(item: dict) -> dict:
    """처방약(또는 e약은요에 없는 약): 허가 문서에서 정해진 항목만 꺼낸다. 용량 숫자는 넘기지 않는다."""
    kind = clean(item.get("ETC_OTC_CODE"))
    efficacy, cut = clip(doc_text(item.get("EE_DOC_DATA")), 600)
    elderly, _ = clip(elderly_section(item.get("NB_DOC_DATA")), 500)
    return {
        "status": "찾음",
        "item_seq": digits(item.get("ITEM_SEQ")),
        "name": clean(item.get("ITEM_NAME")),
        "kind": kind,
        "basis": "의약품 제품 허가 상세정보",
        "efficacy": efficacy,
        "efficacy_truncated": cut,
        "elderly_caution": elderly,
        "usage_tips": usage_tips(item.get("UD_DOC_DATA")),
        "omitted": "허가 문서의 용법·용량 수치와 그 밖의 사용상 주의사항",
        "source": f"{SOURCE} (의약품 제품 허가정보)",
    }


# ── 3. DUR 주의 (check_dur) ───────────────────────────────────────────────

def analyze_dur(names: dict[str, str], combo: dict[str, list[dict]],
                elderly: dict[str, list[dict]], efficacy: dict[str, list[dict]]) -> dict:
    """품목기준코드 → 이름, 그리고 약마다 받아 온 DUR 행으로 목록 안의 주의 사항을 정리한다."""
    seqs = set(names)
    pairs: dict[tuple[str, str], dict] = {}
    for seq in sorted(combo):
        for row in combo[seq]:
            other = str(row.get("MIXTURE_ITEM_SEQ") or "")
            if other in seqs and other != seq:
                key = tuple(sorted((seq, other)))
                pairs.setdefault(key, {
                    "drugs": [names[key[0]], names[key[1]]],
                    "reason": clean(row.get("PROHBT_CONTENT")),
                })
    elderly_hits = []
    for seq in sorted(elderly):
        rows = elderly[seq]
        if rows:
            content = next((clean(r.get("PROHBT_CONTENT")) for r in rows if clean(r.get("PROHBT_CONTENT"))), "")
            elderly_hits.append({"drug": names[seq], "content": content})
    groups: dict[str, list[dict]] = {}
    for seq in sorted(efficacy):
        seen = set()
        for row in efficacy[seq]:
            group = clean(row.get("EFFECT_NAME"))
            if group and group not in seen:
                seen.add(group)
                groups.setdefault(group, []).append({"drug": names[seq], "series": clean(row.get("SERS_NAME"))})
    duplicates = [{"group": g, "drugs": lst} for g, lst in sorted(groups.items()) if len(lst) >= 2]
    found = bool(pairs or elderly_hits or duplicates)
    return {
        "status": "주의 있음" if found else "확인된 주의 없음",
        "checked": [names[s] for s in sorted(names)],
        "combination_taboo": list(pairs.values()),
        "elderly_caution": elderly_hits,
        "efficacy_duplicate": duplicates,
        "coverage": "DUR 품목정보에 등록된 항목만 대조한 결과이며, 등록되지 않은 조합의 안전성은 판단하지 않음",
        "source": f"{SOURCE} (의약품안전사용서비스 DUR 품목정보)",
    }


# ── 4. 하루 복용표 (make_schedule) ────────────────────────────────────────

_SLOT_PATTERNS = (
    ("아침", r"아침|조식"),
    ("점심", r"점심|중식"),
    ("저녁", r"저녁|석식"),
    ("자기 전", r"자기\s*전|잠자기\s*전|잘\s*때|취침"),
)
_AS_NEEDED = r"필요\s*(할\s*때|시)|아플\s*때|통증\s*시|열\s*날\s*때"
_TIMING = r"식전(?:\s*\d+\s*분)?|식후(?:\s*\d+\s*분)?|식간|공복|식사\s*중|식사와\s*함께"
_DOSE = r"(\d+\s*/\s*\d+|\d+(?:\.\d+)?|반|한|두|세|네)\s*(정|알|캡슐|포|봉|mL|ml|방울|스푼)"
_KOR_NUM = {"반": "0.5", "한": "1", "두": "2", "세": "3", "네": "4"}


def parse_when(text: str) -> dict:
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    slots = [slot for slot, pattern in _SLOT_PATTERNS if re.search(pattern, t)]
    m = re.search(_DOSE, t)
    dose = None
    if m:
        num = _KOR_NUM.get(m.group(1), re.sub(r"\s+", "", m.group(1)))
        dose = f"{num}{m.group(2)}"
    timing = re.search(_TIMING, t)
    return {
        "slots": slots,
        "dose": dose,
        "note": re.sub(r"\s+", " ", timing.group(0)).strip() if timing else None,
        "as_needed": bool(re.search(_AS_NEEDED, t)) and not slots,
    }


def make_schedule(entries: list[dict]) -> dict:
    rows = {slot: [] for slot in SLOTS}
    as_needed, need_to_ask = [], []
    for entry in entries:
        raw = str(entry.get("name") or "").strip()
        if not raw:
            continue
        name = safe_label(raw)  # 표에는 정제한 이름만 넣는다
        if not name:
            need_to_ask.append({"name": "(확인할 수 없는 이름)", "reason": "약 이름으로 쓸 수 없는 글자가 들어 있음"})
            continue
        p = parse_when(str(entry.get("when") or ""))
        item = {"name": name, "dose": p["dose"] or "약봉투에 적힌 양", "note": p["note"]}
        if p["as_needed"]:
            as_needed.append(item)
        elif not p["slots"]:
            need_to_ask.append({"name": name, "reason": "복용 시간대(아침·점심·저녁·자기 전)를 알 수 없음"})
        else:
            for slot in p["slots"]:
                rows[slot].append(item)

    def cell(items):
        if not items:
            return "—"
        return ", ".join(f"{i['name']} {i['dose']}" + (f" ({i['note']})" if i["note"] else "") for i in items)

    lines = ["| 시간 | 드실 약 |", "| --- | --- |"] + [f"| {slot} | {cell(rows[slot])} |" for slot in SLOTS]
    if as_needed:
        lines.append(f"| 필요할 때 | {cell(as_needed)} |")
    return {
        "status": "다시 물어볼 약 있음" if need_to_ask else "완성",
        "schedule": [{"slot": slot, "items": rows[slot]} for slot in SLOTS],
        "as_needed": as_needed,
        "need_to_ask": need_to_ask,
        "table": "\n".join(lines),
        "basis": "사용자가 말한 약봉투의 복용 시간",
    }
