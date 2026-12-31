"""머물지도 서버. 화면(frontend/)과 /api/ 경로를 같은 주소에서 제공한다."""

import logging
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from core import places

BASE_DIR = Path(__file__).resolve().parent

# 로컬에서만 .env 를 읽는다. 배포 환경에는 .env 파일이 없고 Vercel 환경변수가 쓰인다.
load_dotenv(BASE_DIR / ".env")

log = logging.getLogger("uvicorn.error")
# httpx는 INFO 로그에 요청 주소를 통째로 남긴다. 주소에 인증키가 들어 있어 막아 둔다.
logging.getLogger("httpx").setLevel(logging.WARNING)

PLACES_FAILED = "장소 정보를 불러오지 못했습니다. 잠시 뒤 다시 시도해 주세요."
BAD_REQUEST = "지역과 장소 종류를 다시 골라 주세요."

app = FastAPI(title="머물지도")


@app.get("/api/ping")
def ping():
    return {"status": "ok"}


@app.get("/api/options")
def options():
    """화면의 선택 상자에 넣을 지역과 장소 종류."""
    try:
        regions = places.fetch_regions()
    except places.PlacesError as exc:
        log.error("시도 목록 호출 실패: %s", exc)
        return JSONResponse({"regions": [], "error": PLACES_FAILED}, status_code=502)
    types = [{"code": code, "name": name} for code, name in places.PLACE_TYPES.items()]
    return {"regions": regions, "types": types}


@app.get("/api/recommend")
def recommend(region: str = "", type: str = ""):
    if not (region.isascii() and region.isdigit()) or type not in places.PLACE_TYPES:
        return JSONResponse({"items": [], "error": BAD_REQUEST}, status_code=400)

    try:
        found = places.fetch_places(region, type)
    except places.PlacesError as exc:
        log.error("장소 목록 호출 실패: %s", exc)
        return JSONResponse({"items": [], "error": PLACES_FAILED}, status_code=502)
    return {"items": found}


# /api/ 경로가 먼저 처리되고, 나머지 주소는 frontend/ 의 파일을 돌려준다.
app.frontend("/", directory=BASE_DIR / "frontend", fallback=None)
