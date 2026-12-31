"""머물지도 서버. 화면(frontend/)과 /api/ 경로를 같은 주소에서 제공한다."""

from pathlib import Path

from fastapi import FastAPI

BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BASE_DIR / "frontend"

app = FastAPI(title="머물지도")


@app.get("/api/ping")
async def ping():
    return {"status": "ok"}


# /api/ 경로가 먼저 처리되고, 나머지 주소는 frontend/ 의 파일을 돌려준다.
# 배포에서는 화면을 GitHub Pages가 주고 이 서버는 같은 주소의 /api/ 요청만 받는다.
# 그때는 서버 쪽에 frontend 폴더가 없으므로 이 연결을 건너뛴다.
if FRONTEND_DIR.is_dir():
    app.frontend("/", directory=FRONTEND_DIR, fallback=None)
