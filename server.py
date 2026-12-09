"""약챙김 MCP 서버 (MCP Streamable HTTP).

실행: python server.py  → http://0.0.0.0:8000/mcp  (MCP_PORT 환경 변수가 있으면 그 포트)
필요한 환경 변수: DATA_GO_KR_SERVICE_KEY (공공데이터포털 일반 인증키. 빌더에서는 '시크릿'에 넣는다)

도구 설명에는 기능만 적는다. 결과를 어떻게 쓸지(되묻기, 출처 표시 등)는 에이전트 지시문이 정한다.
"""
from __future__ import annotations

import os
from typing import Annotated

import uvicorn
from pydantic import BaseModel, Field

from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations

from service import Yakchaengkim

INSTRUCTIONS = (
    "식품의약품안전처 공공데이터(의약품 제품 허가정보, e약은요, DUR 품목정보)로 "
    "의약품 품목 조회, 약 설명 자료, DUR 대조, 하루 복용표 생성을 제공하는 서버."
)

server = MCPServer(name="yakchaengkim", title="약챙김", instructions=INSTRUCTIONS, version="1.0.1")
app_logic = Yakchaengkim()

# 조회만 하는 도구: 외부(식약처 API)를 읽기만 하고, 아무것도 바꾸지 않는다.
READ_EXTERNAL = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True,
                                open_world_hint=True)
# 계산만 하는 도구: 외부 호출 없이 입력으로만 결과를 만든다.
COMPUTE_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True,
                               open_world_hint=False)


class ScheduleEntry(BaseModel):
    name: str = Field(description="약 이름 (예: 노바스크정5밀리그람)")
    when: str = Field(description="복용 시간과 양을 적은 문장 (예: 아침 저녁 식후 1정)")


@server.tool(
    name="find_drug",
    title="약 이름으로 허가 품목 찾기",
    description=(
        "약 이름 하나로 식품의약품안전처 의약품 제품 허가정보에서 품목을 찾는다. "
        "결과의 status는 '확정'(품목 하나와 item_seq), '후보 여러 개' 또는 '확인 필요'(candidates 목록), "
        "'못 찾음' 중 하나다. 이름이 정확히 하나로 맞을 때만 '확정'이다."
    ),
    annotations=READ_EXTERNAL,
)
async def find_drug(name: Annotated[str, Field(description="약 이름 (예: 타이레놀정500밀리그람)")]) -> dict:
    return await app_logic.find_drug(name)


@server.tool(
    name="drug_guide",
    title="약 설명 자료 가져오기",
    description=(
        "품목기준코드(item_seq) 하나로 약의 효능, 복용 요령, 주의 정보를 돌려준다. "
        "일반의약품은 e약은요의 소비자용 문장, 처방약은 허가 문서의 효능효과, '고령자에 대한 투여' 항목, "
        "정해진 복용 요령 문구다. 허가 문서의 용법·용량 수치는 포함하지 않는다."
    ),
    annotations=READ_EXTERNAL,
)
async def drug_guide(item_seq: Annotated[str, Field(description="품목기준코드 (예: 200610660)")]) -> dict:
    return await app_logic.drug_guide(item_seq)


@server.tool(
    name="check_dur",
    title="함께 먹을 때 주의 확인 (DUR)",
    description=(
        "품목기준코드 목록(최대 15개)을 식품의약품안전처 DUR 품목정보와 대조해, 목록 안의 병용금기 조합, "
        "노인주의 품목, 효능군 중복을 돌려준다. DUR에 등록된 항목만 대조한다."
    ),
    annotations=READ_EXTERNAL,
)
async def check_dur(item_seqs: Annotated[list[str], Field(description="품목기준코드 목록")]) -> dict:
    return await app_logic.check_dur(item_seqs)


@server.tool(
    name="make_schedule",
    title="하루 복용표 만들기",
    description=(
        "약 이름과 복용 시간 문장의 목록으로 아침·점심·저녁·자기 전 하루 복용표(마크다운 표)를 규칙에 따라 만든다. "
        "시간대를 알 수 없는 약은 need_to_ask에, 필요할 때 먹는 약은 as_needed에 담는다."
    ),
    annotations=COMPUTE_ONLY,
)
async def make_schedule(entries: Annotated[list[ScheduleEntry], Field(description="약마다 이름과 복용 시간")]) -> dict:
    return app_logic.make_schedule([e.model_dump() for e in entries])


def build_app():
    inner = server.streamable_http_app(
        streamable_http_path="/mcp",
        stateless_http=True,
        json_response=True,
        host="0.0.0.0",
        # 빌더의 게이트웨이 뒤에서 도는 서버라 Host 검사를 끈다 (브라우저용 DNS 리바인딩 방어 대상이 아님).
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )

    async def app(scope, receive, send):
        if scope["type"] == "http":
            path = scope.get("path") or "/"
            accept = dict(scope.get("headers") or []).get(b"accept", b"").decode("latin-1")
            if path in ("/healthz", "/health") or (path == "/" and scope.get("method") == "GET"
                                                   and "text/event-stream" not in accept):
                await send({"type": "http.response.start", "status": 200,
                            "headers": [(b"content-type", b"application/json")]})
                await send({"type": "http.response.body", "body": b'{"status":"ok"}'})
                return
            if path in ("/", "/mcp/"):
                scope = dict(scope, path="/mcp", raw_path=b"/mcp")
        await inner(scope, receive, send)

    return app


if __name__ == "__main__":
    uvicorn.run(build_app(), host="0.0.0.0", port=int(os.environ.get("MCP_PORT", "8000")),
                proxy_headers=True, forwarded_allow_ips="*", access_log=False)
