"""머물지도 서버. 화면(frontend/)과 /api/ 경로를 같은 주소에서 제공한다."""

import asyncio
import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from core import nearby, places, reasons

BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BASE_DIR / "frontend"
ENV_FILE = BASE_DIR / ".env"

# 로컬에서만 .env 를 읽는다. 배포 환경에는 .env 파일이 없고 배포 서비스에 등록한 환경변수가 쓰인다.
if ENV_FILE.is_file():
    from dotenv import load_dotenv

    load_dotenv(ENV_FILE)

log = logging.getLogger("uvicorn.error")
# httpx2는 INFO 로그에 요청 주소를 통째로 남긴다. 주소에 인증키가 들어 있어 막아 둔다.
logging.getLogger("httpx2").setLevel(logging.WARNING)

PLACES_FAILED = "장소 정보를 불러오지 못했습니다. 잠시 뒤 다시 시도해 주세요."
REASONS_FAILED = "추천 이유를 불러오지 못한 장소가 있습니다."
BAD_REQUEST = "지역, 장소 종류, 말투를 다시 골라 주세요."

app = FastAPI(title="머물지도")


@app.get("/api/ping")
async def ping():
    return {"status": "ok"}


@app.get("/api/options")
async def options():
    """화면의 선택 상자에 넣을 지역, 장소 종류, 말투."""
    try:
        regions = await places.fetch_regions()
    except places.PlacesError as exc:
        log.error("시도 목록 호출 실패: %s", exc)
        return JSONResponse({"regions": [], "error": PLACES_FAILED}, status_code=502)
    types = [{"code": code, "name": name} for code, name in places.PLACE_TYPES.items()]
    tones = [{"code": code, "name": tone["name"]} for code, tone in reasons.TONES.items()]
    return {"regions": regions, "types": types, "tones": tones}


@app.get("/api/recommend")
async def recommend(region: str = "", type: str = "", tone: str = ""):
    valid_region = region.isascii() and region.isdigit()
    if not valid_region or type not in places.PLACE_TYPES or tone not in reasons.TONES:
        return JSONResponse({"items": [], "error": BAD_REQUEST}, status_code=400)

    try:
        found = await places.fetch_places(region, type)
    except places.PlacesError as exc:
        log.error("장소 목록 호출 실패: %s", exc)
        return JSONResponse({"items": [], "error": PLACES_FAILED}, status_code=502)
    if not found:
        return {"items": []}

    # 화면과 LLM에 같은 목록을 쓴다. 추천 이유(LLM)와 가까운 지하철역(카카오)을 동시에 요청하고,
    # 둘 중 무엇이 실패해도 목록은 남긴다.
    written, stations = await asyncio.gather(
        _reasons(found, places.PLACE_TYPES[type], tone),
        _stations(found),
    )

    # 화면에는 장소 번호(id)를 빼고 보낸다. 번호는 장소와 추천 이유를 잇는 데만 쓴다.
    items = [
        {
            "name": place["name"],
            "address": place["address"],
            "image": place["image"],
            "reason": written.get(place["id"]),
            "station": stations.get(place["id"]),
            "map_url": nearby.map_link(place),
        }
        for place in found
    ]
    result = {"items": items}
    if len(written) < len(found):
        result["notice"] = REASONS_FAILED
    return result


async def _reasons(found: list[dict], type_name: str, tone: str) -> dict:
    try:
        return await reasons.fetch_reasons(found, type_name, tone)
    except reasons.ReasonsError as exc:
        log.error("추천 이유 호출 실패: %s", exc)
        return {}


async def _stations(found: list[dict]) -> dict:
    stations, failure = await nearby.fetch_stations(found)
    if failure:
        log.error("가까운 지하철역 호출 실패: %s", failure)
    return stations


@app.get("/api/{rest:path}")
async def unknown_api(rest: str):
    """없는 /api/ 주소는 화면 대신 JSON으로 알린다."""
    return JSONResponse({"error": "없는 API 주소입니다."}, status_code=404)


# /api/ 경로가 먼저 처리되고, 나머지 주소는 frontend/ 의 파일을 돌려준다.
# 없는 주소는 frontend/404.html 을 404 상태로 돌려준다.
# 배포에서는 화면을 GitHub Pages가 주고 이 서버는 같은 주소의 /api/ 요청만 받는다.
# 그때는 서버 쪽에 frontend 폴더가 없으므로 이 연결을 건너뛴다.
if FRONTEND_DIR.is_dir():
    app.frontend("/", directory=FRONTEND_DIR, fallback="404.html")
