FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY logic.py mfds.py service.py server.py ./

RUN useradd --create-home --uid 10001 app
USER app

# 빌더 MCP Server 기본 포트(8000). MCP 엔드포인트: /mcp (루트 / 로 와도 같은 곳으로 보냄)
EXPOSE 8000
CMD ["python", "server.py"]
