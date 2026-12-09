"""식약처 공공데이터 API 호출 (표준 라이브러리만 사용).

- 서비스 키는 환경 변수 DATA_GO_KR_SERVICE_KEY 에서만 읽고, 오류 문구·로그에 남기지 않는다.
- 같은 요청은 일정 시간 기억해 두어(캐시) 같은 입력에 같은 결과를 돌려주고 호출 수를 아낀다.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable

BASE = "https://apis.data.go.kr/1471000"
URLS = {
    "permit_list": f"{BASE}/DrugPrdtPrmsnInfoService08/getDrugPrdtPrmsnInq08",
    "permit_detail": f"{BASE}/DrugPrdtPrmsnInfoService08/getDrugPrdtPrmsnDtlInq08",
    "easy": f"{BASE}/DrbEasyDrugInfoService/getDrbEasyDrugList",
    "dur_combo": f"{BASE}/DURPrdlstInfoService03/getUsjntTabooInfoList03",
    "dur_elderly": f"{BASE}/DURPrdlstInfoService03/getOdsnAtentInfoList03",
    "dur_efficacy": f"{BASE}/DURPrdlstInfoService03/getEfcyDplctInfoList03",
}
KEY_PARAM = {"easy": "ServiceKey"}  # 나머지는 serviceKey (공식 명세 표기)

Fetch = Callable[[str, float], tuple[int, bytes]]


class MfdsError(Exception):
    """사용자에게 그대로 보여 줘도 되는 오류 (키나 주소를 담지 않는다)."""


def encode_key(raw: str) -> str:
    raw = (raw or "").strip()
    return raw if re.search(r"%[0-9A-Fa-f]{2}", raw) else urllib.parse.quote(raw, safe="")


def urllib_fetch(url: str, timeout: float) -> tuple[int, bytes]:
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "yakchaengkim-mcp/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as err:
        return err.code, b""


def header_body(obj) -> tuple[dict, dict]:
    if not isinstance(obj, dict):
        return {}, {}
    if isinstance(obj.get("response"), dict):
        obj = obj["response"]
    header = obj.get("header") if isinstance(obj.get("header"), dict) else {}
    body = obj.get("body") if isinstance(obj.get("body"), dict) else {}
    return header, body


def extract_items(body: dict) -> list[dict]:
    items = body.get("items") if isinstance(body, dict) else None
    if isinstance(items, dict):
        items = items.get("item")
    if isinstance(items, dict):
        items = [items]
    if not isinstance(items, list):
        return []
    out = []
    for it in items:
        if isinstance(it, dict) and set(it) == {"item"} and isinstance(it["item"], dict):
            it = it["item"]
        if isinstance(it, dict):
            # 실제 응답에 'TYPE_NAME  ' 처럼 뒤에 빈칸이 붙은 필드 이름이 있어 정리한다.
            out.append({str(k).strip(): v for k, v in it.items()})
    return out


class MfdsClient:
    def __init__(self, key: str | None = None, fetch: Fetch | None = None,
                 timeout: float = 15.0, ttl: float = 6 * 3600, concurrency: int = 6):
        self._key = encode_key(os.environ.get("DATA_GO_KR_SERVICE_KEY", "") if key is None else key)
        self._fetch = fetch or urllib_fetch
        self._timeout = timeout
        self._ttl = ttl
        self._cache: dict[tuple, tuple[float, tuple[int, list[dict]]]] = {}
        self._sem = asyncio.Semaphore(concurrency)

    @property
    def configured(self) -> bool:
        return bool(self._key)

    async def get(self, op: str, params: dict) -> tuple[int, list[dict]]:
        if not self._key:
            raise MfdsError("서버에 공공데이터 서비스 키가 설정되지 않았어요.")
        cache_key = (op, tuple(sorted((k, str(v)) for k, v in params.items())))
        hit = self._cache.get(cache_key)
        if hit and time.monotonic() - hit[0] < self._ttl:
            return hit[1]
        query = urllib.parse.urlencode({**params, "type": "json"}, quote_via=urllib.parse.quote)
        url = f"{URLS[op]}?{KEY_PARAM.get(op, 'serviceKey')}={self._key}&{query}"
        status, raw = 0, b""
        async with self._sem:
            for attempt in range(3):
                try:
                    status, raw = await asyncio.to_thread(self._fetch, url, self._timeout)
                except (urllib.error.URLError, TimeoutError, OSError):
                    status, raw = 0, b""
                if status == 200 or status in (401, 403, 404):
                    break
                await asyncio.sleep(0.4 * (attempt + 1))
        if status != 200:
            raise MfdsError("식약처 API에 연결하지 못했어요." if status == 0
                            else f"식약처 API가 오류를 돌려줬어요 (HTTP {status}).")
        try:
            obj = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise MfdsError("식약처 API가 예상과 다른 형식으로 응답했어요.") from None
        header, body = header_body(obj)
        code = str(header.get("resultCode", "00"))
        if code not in ("00", "0"):
            raise MfdsError(f"식약처 API 오류예요 (resultCode {code}).")
        result = (int(body.get("totalCount") or 0), extract_items(body))
        self._cache[cache_key] = (time.monotonic(), result)
        return result

    async def get_all(self, op: str, params: dict, page_size: int = 100, max_pages: int = 20) -> list[dict]:
        rows: list[dict] = []
        page = 1
        while True:
            total, chunk = await self.get(op, {**params, "pageNo": page, "numOfRows": page_size})
            rows += chunk
            if not chunk or len(rows) >= total or page >= max_pages:
                return rows
            page += 1
