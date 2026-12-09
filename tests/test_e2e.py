"""서버를 실제로 띄우고 MCP 클라이언트로 도구 목록과 호출을 확인한다 (식약처 API는 가짜)."""
import asyncio
import json
import os
import socket
import sys
import threading
import time
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import uvicorn  # noqa: E402
from mcp import ClientSession  # noqa: E402
from mcp.client.streamable_http import streamable_http_client  # noqa: E402

import server  # noqa: E402
from mfds import MfdsClient  # noqa: E402
from tests import fixtures  # noqa: E402


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _start():
    server.app_logic.client = MfdsClient(key="TEST+KEY/abc==", fetch=fixtures.fake_fetch)
    port = _free_port()
    cfg = uvicorn.Config(server.build_app(), host="127.0.0.1", port=port, log_level="warning")
    srv = uvicorn.Server(cfg)
    threading.Thread(target=srv.run, daemon=True).start()
    for _ in range(100):
        if srv.started:
            break
        time.sleep(0.05)
    return srv, port


async def _session_calls(url):
    async with streamable_http_client(url) as streams:
        read, write = streams[0], streams[1]
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            names = sorted(t.name for t in tools.tools)
            found = await session.call_tool("find_drug", {"name": "노바스크정5밀리그람"})
            dur = await session.call_tool("check_dur", {"item_seqs": ["200610660", "199400486", "202106092"]})
            sched = await session.call_tool("make_schedule", {"entries": [
                {"name": "노바스크정5밀리그람", "when": "아침 1정"}, {"name": "에어탈정", "when": "아침 저녁 식후 1정"}]})
            guide = await session.call_tool("drug_guide", {"item_seq": "199400486"})
            return names, tools, found, dur, sched, guide


def _payload(result):
    if getattr(result, "structured_content", None):
        return result.structured_content
    if getattr(result, "structuredContent", None):
        return result.structuredContent
    return json.loads(result.content[0].text)


def test_mcp_roundtrip_on_both_paths():
    srv, port = _start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/") as r:
            assert r.status == 200 and json.loads(r.read()) == {"status": "ok"}
        for path in ("/mcp", "/"):
            names, tools, found, dur, sched, guide = asyncio.run(_session_calls(f"http://127.0.0.1:{port}{path}"))
            assert names == ["check_dur", "drug_guide", "find_drug", "make_schedule"]
            desc = {t.name: t.description for t in tools.tools}
            # 도구 설명에는 기능만: 에이전트에게 시키는 문장(…하세요/…마세요)이 없어야 한다 (빌더 자동 검수 기준)
            for name, text in desc.items():
                assert not any(d in text for d in ("하세요", "마세요", "주세요", "부르세요", "쓰세요")), name
            assert "확정" in desc["find_drug"]
            ann = {t.name: t.annotations for t in tools.tools}
            assert all(a is not None and a.read_only_hint and a.destructive_hint is False for a in ann.values())
            assert ann["make_schedule"].open_world_hint is False and ann["find_drug"].open_world_hint is True
            schema = {t.name: json.dumps(t.input_schema, ensure_ascii=False) for t in tools.tools}
            assert not any(d in s for s in schema.values() for d in ("하세요", "마세요", "그대로 쓴다"))
            assert _payload(found)["status"] == "확정"
            assert _payload(dur)["efficacy_duplicate"][0]["group"] == "해열진통소염제"
            assert "| 아침 | 노바스크정5밀리그람 1정, 에어탈정 1정 (식후) |" in _payload(sched)["table"]
            assert _payload(guide)["usage_tips"] == ["씹거나 부수지 말고 그대로 삼키세요"]
    finally:
        srv.should_exit = True
