"""카카오 로컬 API 호출. 장소마다 가장 가까운 지하철역을 찾고, 카카오맵 주소를 만든다."""

import asyncio
import json
import os
from urllib.parse import quote

from . import http

SEARCH_URL = "https://dapi.kakao.com/v2/local/search/category.json"
# 추천 이유를 쓰기 전에 먼저 부르므로 오래 기다리지 않는다. 늦으면 역 정보 없이 진행한다.
TIMEOUT_SECONDS = 3

# 카카오 카테고리 그룹 코드: 지하철역
SUBWAY = "SW8"
# 이 거리(m) 안에 역이 없으면 보여 주지 않는다.
RADIUS_METERS = 2000


class NearbyError(Exception):
    """카카오 로컬 API에서 정상 응답을 받지 못했다."""


async def fetch_station(x: float, y: float) -> dict | None:
    """좌표(경도 x, 위도 y)에서 가장 가까운 지하철역 {name, distance}. 반경 안에 없으면 None."""
    key = os.getenv("KAKAO_REST_API_KEY", "").strip()
    if not key:
        raise NearbyError("환경변수 KAKAO_REST_API_KEY가 없음")

    query = {
        "category_group_code": SUBWAY,
        "x": x,
        "y": y,
        "radius": RADIUS_METERS,
        "sort": "distance",
        "size": 1,
    }
    try:
        status, text = await http.get_text(
            SEARCH_URL,
            params=query,
            headers={"Authorization": f"KakaoAK {key}"},
            timeout=TIMEOUT_SECONDS,
        )
    except http.HttpError as exc:
        raise NearbyError(f"연결 실패: {exc}") from None

    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if status != 200:
        # 오류 응답에는 errorType(예: AccessDeniedError)이 온다. 원인을 찾을 수 있게 함께 남긴다.
        kind = data.get("errorType") if isinstance(data, dict) else None
        raise NearbyError(f"HTTP {status} {kind or ''}".strip())

    try:
        documents = data["documents"]
        if not documents:
            return None
        nearest = documents[0]
        return {"name": str(nearest["place_name"]), "distance": int(nearest["distance"])}
    except (KeyError, TypeError, ValueError):
        raise NearbyError("예상과 다른 응답 모양") from None


async def fetch_stations(places: list[dict]) -> tuple[dict[str, dict], str | None]:
    """({장소 id: 가까운 지하철역}, 실패 이유). 좌표가 없거나 실패한 장소는 빠진다.

    장소마다 한 번씩, 동시에 요청한다. 일부가 실패해도 받은 것은 돌려준다.
    """
    located = [place for place in places if place.get("x") is not None and place.get("y") is not None]
    results = await asyncio.gather(
        *(fetch_station(place["x"], place["y"]) for place in located),
        return_exceptions=True,
    )

    stations: dict[str, dict] = {}
    failure = None
    for place, result in zip(located, results):
        if isinstance(result, NearbyError):
            failure = failure or str(result)
        elif isinstance(result, BaseException):
            failure = failure or type(result).__name__
        elif result:
            stations[place["id"]] = result
    return stations, failure


def map_link(place: dict) -> str:
    """카카오맵에서 이 장소를 여는 주소. 좌표가 있으면 그 위치에 핀을 찍고, 없으면 이름으로 검색한다."""
    # 이름과 좌표를 쉼표로 구분하는 주소라서 이름의 쉼표는 뺀다.
    name = quote(place["name"].replace(",", " "), safe="")
    if place.get("x") is not None and place.get("y") is not None:
        return f"https://map.kakao.com/link/map/{name},{place['y']},{place['x']}"
    return f"https://map.kakao.com/link/search/{name}"
