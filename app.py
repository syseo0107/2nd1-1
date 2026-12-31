"""머물지도 서버. 화면(frontend/)과 /api/ 경로를 같은 주소에서 제공한다."""

from pathlib import Path

from fastapi import FastAPI

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(title="머물지도")


@app.get("/api/ping")
def ping():
    return {"status": "ok"}


# /api/ 경로가 먼저 처리되고, 나머지 주소는 frontend/ 의 파일을 돌려준다.
app.frontend("/", directory=BASE_DIR / "frontend", fallback=None)
