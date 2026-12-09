"""도구 4개의 실제 동작 (MCP와 무관하게 시험할 수 있게 분리)."""
from __future__ import annotations

import asyncio
import re

import logic
from mfds import MfdsClient, MfdsError

MAX_DRUGS = 15


def _error(err: Exception) -> dict:
    return {"status": "오류", "message": f"{err} 잠시 뒤 다시 시도해 주세요.", "source": logic.SOURCE}


def _seq(value) -> str:
    return re.sub(r"\D", "", str(value or ""))


class Yakchaengkim:
    def __init__(self, client: MfdsClient | None = None):
        self.client = client or MfdsClient()

    async def find_drug(self, name: str) -> dict:
        name = str(name or "").strip()
        if not name:
            return {"status": "못 찾음", "query": name, "message": "약 이름이 비어 있어요.", "source": logic.SOURCE}
        exact_keys = set(logic.name_variants(name))
        try:
            for key in logic.search_keys(name):
                _, rows = await self.client.get("permit_list", {"item_name": key, "pageNo": 1, "numOfRows": 30})
                if any(logic.is_active(r) for r in rows):
                    return logic.decide_drug(name, rows, widened=key not in exact_keys)
            return logic.decide_drug(name, [])
        except MfdsError as err:
            return _error(err)

    async def _detail(self, seq: str) -> dict | None:
        _, rows = await self.client.get("permit_detail", {"item_seq": seq, "pageNo": 1, "numOfRows": 3})
        return next((r for r in rows if _seq(r.get("ITEM_SEQ")) == seq), None)

    async def drug_guide(self, item_seq: str) -> dict:
        seq = _seq(item_seq)
        if not seq:
            return {"status": "못 찾음", "message": "품목기준코드가 비어 있어요. find_drug로 먼저 품목을 확정하세요.",
                    "source": logic.SOURCE}
        try:
            item = await self._detail(seq)
            if not item:
                return {"status": "못 찾음", "item_seq": seq,
                        "message": "이 품목기준코드의 허가 정보를 찾지 못했어요.", "source": logic.SOURCE}
            if str(item.get("ETC_OTC_CODE") or "").strip() == "일반의약품":
                _, easy = await self.client.get("easy", {"itemSeq": seq, "pageNo": 1, "numOfRows": 3})
                hit = next((e for e in easy if _seq(e.get("itemSeq")) == seq), None)
                if hit:
                    return logic.guide_from_easy(item, hit)
            return logic.guide_from_permit(item)
        except MfdsError as err:
            return _error(err)

    async def check_dur(self, item_seqs: list[str]) -> dict:
        seqs = list(dict.fromkeys(s for s in (_seq(v) for v in (item_seqs or [])) if s))[:MAX_DRUGS]
        if not seqs:
            return {"status": "오류", "message": "확인할 품목기준코드가 없어요. find_drug로 먼저 품목을 확정하세요.",
                    "source": logic.SOURCE}
        try:
            details = await asyncio.gather(*(self._detail(s) for s in seqs))
            names = {s: (logic.base_name(d.get("ITEM_NAME")) if d else s) for s, d in zip(seqs, details)}

            async def rows_for(op: str) -> dict[str, list[dict]]:
                results = await asyncio.gather(*(self.client.get_all(op, {"itemSeq": s}) for s in seqs))
                return {s: [r for r in rows if _seq(r.get("ITEM_SEQ")) == s] for s, rows in zip(seqs, results)}

            combo, elderly, efficacy = await asyncio.gather(
                rows_for("dur_combo"), rows_for("dur_elderly"), rows_for("dur_efficacy"))
            return logic.analyze_dur(names, combo, elderly, efficacy)
        except MfdsError as err:
            return _error(err)

    @staticmethod
    def make_schedule(entries: list[dict]) -> dict:
        return logic.make_schedule(entries or [])
