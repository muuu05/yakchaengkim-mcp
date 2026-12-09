"""약챙김 MCP 서버 (MCP Streamable HTTP).

실행: python server.py  → http://0.0.0.0:8000/mcp  (MCP_PORT 환경 변수가 있으면 그 포트)
필요한 환경 변수: DATA_GO_KR_SERVICE_KEY (공공데이터포털 일반 인증키. 빌더에서는 '시크릿'에 넣는다)
"""
from __future__ import annotations

import os

import uvicorn
from pydantic import BaseModel, Field

from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

from service import Yakchaengkim

INSTRUCTIONS = (
    "약챙김: 부모님 약봉투의 약 이름과 복용 시간을 받아 식품의약품안전처 공공데이터로 품목을 확인하고, "
    "쉬운 설명의 재료, DUR 주의, 하루 복용표를 돌려줍니다. 진단이나 처방 판단은 하지 않습니다."
)

server = MCPServer(name="yakchaengkim", title="약챙김", instructions=INSTRUCTIONS, version="1.0.0")
app_logic = Yakchaengkim()


class ScheduleEntry(BaseModel):
    name: str = Field(description="약 이름. find_drug로 확정한 이름을 그대로 쓴다 (예: 노바스크정5밀리그람)")
    when: str = Field(description="사용자가 말한 복용 시간과 양 그대로 (예: '아침 저녁 식후 1정', '자기 전 1알')")


@server.tool(
    name="find_drug",
    title="약 이름으로 허가 품목 찾기",
    description=(
        "약봉투에 적힌 약 이름 하나로 식약처 허가 품목을 찾습니다. 약이 여러 개면 약마다 한 번씩 부르세요. "
        "status가 '확정'이면 item.item_seq를 drug_guide와 check_dur에 쓰세요. "
        "'후보 여러 개'나 '확인 필요'면 candidates를 사용자에게 보여 주고 약봉투의 약을 골라 달라고 하세요. 추측해서 고르지 마세요. "
        "'못 찾음'이면 약봉투 글자를 다시 확인해 달라고 하세요."
    ),
)
async def find_drug(name: str) -> dict:
    return await app_logic.find_drug(name)


@server.tool(
    name="drug_guide",
    title="약 설명 재료 가져오기",
    description=(
        "find_drug로 확정한 품목기준코드(item_seq)로 약의 효능, 먹는 법, 주의할 점을 가져옵니다. "
        "일반의약품은 e약은요의 소비자용 문장을, 처방약은 허가 문서의 효능효과, '고령자에 대한 투여' 항목, 복용 요령을 줍니다. "
        "여기 없는 효능·용량은 만들지 말고, 처방약의 먹는 양과 시간은 사용자가 말한 약봉투 내용을 따르세요."
    ),
)
async def drug_guide(item_seq: str) -> dict:
    return await app_logic.drug_guide(item_seq)


@server.tool(
    name="check_dur",
    title="함께 먹을 때 주의 확인 (DUR)",
    description=(
        "확정한 품목기준코드 목록으로 식약처 DUR의 병용금기, 노인주의, 효능군 중복을 확인합니다. "
        "결과는 알리기만 하고, 함께 드셔도 되는지는 '의사·약사에게 확인하세요'라고 안내하세요. "
        "목록에 없다고 안전하다는 뜻은 아닙니다."
    ),
)
async def check_dur(item_seqs: list[str]) -> dict:
    return await app_logic.check_dur(item_seqs)


@server.tool(
    name="make_schedule",
    title="하루 복용표 만들기",
    description=(
        "약마다 사용자가 말한 복용 시간을 받아 아침·점심·저녁·자기 전 하루 복용표를 코드로 만듭니다. "
        "need_to_ask에 있는 약은 언제 드시는지 사용자에게 다시 물어보세요. table은 고치지 말고 그대로 보여 주세요."
    ),
)
async def make_schedule(entries: list[ScheduleEntry]) -> dict:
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
