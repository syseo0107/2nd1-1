"""한국관광공사 TourAPI 호출. 장소 이름과 주소는 여기서 받은 값만 쓴다."""

import json
import os
import time
from urllib.parse import quote, unquote

from . import http

BASE_URL = "https://apis.data.go.kr/B551011/KorService2"
TIMEOUT_SECONDS = 8
# 정상이 아닌 응답을 로그에 남길 때의 길이. 원인을 찾을 만큼만 남긴다.
LOG_HEAD = 200

# LLM에 보내고 화면에 보여 줄 장소 수의 상한
MAX_PLACES = 6

# TourAPI contentTypeId
PLACE_TYPES = {
    "12": "관광지",
    "14": "문화시설",
    "28": "레포츠",
    "32": "숙박",
    "38": "쇼핑",
    "39": "음식점",
}

# 시도 목록은 자주 바뀌지 않는다. 한 번 받으면 이 시간 동안 다시 부르지 않고 받아 둔 목록을 쓴다.
REGIONS_KEEP_SECONDS = 6 * 60 * 60

# 시도 목록을 한 번도 받지 못한 서버가 호출에 실패했을 때 주는 목록.
# 2027-01-01에 ldongCode2 가 돌려준 값을 순서 그대로 옮겼다. 호출에 성공한 뒤에는 쓰이지 않는다.
REGIONS_SNAPSHOT = (
    ("11", "서울특별시"),
    ("12", "전남광주통합특별시"),
    ("26", "부산광역시"),
    ("27", "대구광역시"),
    ("28", "인천광역시"),
    ("30", "대전광역시"),
    ("31", "울산광역시"),
    ("41", "경기도"),
    ("43", "충청북도"),
    ("44", "충청남도"),
    ("47", "경상북도"),
    ("48", "경상남도"),
    ("50", "제주특별자치도"),
    ("51", "강원특별자치도"),
    ("52", "전북특별자치도"),
    ("36110", "세종특별자치시"),
)


class PlacesError(Exception):
    """장소 데이터 API에서 정상 응답을 받지 못했다."""


def _head(text: str, key: str) -> str:
    """로그에 남길 응답 앞부분. 인증키가 들어 있으면 가린다."""
    head = text[:LOG_HEAD]
    plain = unquote(key)
    for secret in (key, plain, quote(plain, safe="")):
        head = head.replace(secret, "***")
    return head


async def _call(operation: str, params: dict) -> list[dict]:
    key = os.getenv("TOUR_API_KEY", "").strip()
    if not key:
        raise PlacesError("환경변수 TOUR_API_KEY가 없음")

    query = {
        # 인코딩된 키를 넣어도 두 번 인코딩되지 않게 먼저 푼다.
        "serviceKey": unquote(key),
        "MobileOS": "ETC",
        "MobileApp": "meomuljido",
        "_type": "json",
        "pageNo": 1,
        **params,
    }
    try:
        status, text = await http.get_text(f"{BASE_URL}/{operation}", params=query, timeout=TIMEOUT_SECONDS)
    except http.HttpError as exc:
        raise PlacesError(f"연결 실패: {exc}") from None

    # 정상이 아닌 응답은 왜 그런지 알 수 있게 앞부분을 함께 남긴다. 이 글은 로그에만 쓰이고 화면에는 가지 않는다.
    if status != 200:
        raise PlacesError(f"HTTP {status}. 응답 앞부분: {_head(text, key)!r}")

    # 키 오류 등은 HTTP 200이어도 XML이나 다른 모양의 JSON으로 온다.
    try:
        data = json.loads(text)
    except ValueError:
        raise PlacesError(f"JSON이 아닌 응답(인증키 오류일 수 있음). 응답 앞부분: {_head(text, key)!r}") from None

    try:
        header = data["response"]["header"]
        body = data["response"]["body"]
        code = header["resultCode"]
    except (KeyError, TypeError):
        code = data.get("resultCode") if isinstance(data, dict) else None
        raise PlacesError(f"예상과 다른 응답 모양, resultCode={code}. 응답 앞부분: {_head(text, key)!r}") from None
    if code != "0000":
        raise PlacesError(f"오류 응답, resultCode={code}. 응답 앞부분: {_head(text, key)!r}")

    # 결과가 0건이면 items가 빈 문자열로 온다.
    items = body.get("items") or {}
    rows = items.get("item") or []
    return [rows] if isinstance(rows, dict) else rows


async def fetch_regions() -> list[dict]:
    """시도 목록을 [{code, name}] 으로 돌려준다."""
    rows = await _call("ldongCode2", {"numOfRows": 50})
    regions = [
        {"code": str(row["code"]), "name": row["name"]}
        for row in rows
        if row.get("code") and row.get("name")
    ]
    if not regions:
        raise PlacesError("시도 목록이 비어 있음")
    return regions


# 마지막으로 받은 시도 목록과 받은 때. 서버가 떠 있는 동안만 남는다.
_kept: dict = {"regions": None, "at": 0.0}


async def regions() -> tuple[list[dict], str | None]:
    """(시도 목록, 새로 받지 못한 이유). 새로 받았거나 받아 둔 목록이 아직 쓸 만하면 이유는 None.

    시도 목록이 없으면 화면에서 조건을 고를 수 없어 아무것도 하지 못한다. 그래서 이 호출이 실패해도
    목록은 돌려준다. 마지막으로 받은 목록을 주고, 받은 적이 없으면 REGIONS_SNAPSHOT 을 준다.
    실패는 기억해 두지 않으므로 다음 요청에서 다시 부른다.
    """
    kept = _kept["regions"]
    if kept and time.monotonic() - _kept["at"] < REGIONS_KEEP_SECONDS:
        return kept, None
    try:
        fresh = await fetch_regions()
    except PlacesError as exc:
        fallback = kept or [{"code": code, "name": name} for code, name in REGIONS_SNAPSHOT]
        return fallback, str(exc)
    _kept.update(regions=fresh, at=time.monotonic())
    return fresh, None


def _position(row: dict) -> tuple[float, float] | tuple[None, None]:
    """장소의 (경도, 위도). 값이 없거나 우리나라 범위 밖이면 (None, None)."""
    try:
        x, y = float(row.get("mapx")), float(row.get("mapy"))
    except (TypeError, ValueError):
        return None, None
    if 124 <= x <= 132 and 33 <= y <= 39:
        return x, y
    return None, None


async def fetch_places(region: str, place_type: str) -> list[dict]:
    """조건에 맞는 장소를 최대 MAX_PLACES곳 돌려준다. 없으면 빈 목록."""
    rows = await _call(
        "areaBasedList2",
        {
            "numOfRows": MAX_PLACES,
            "arrange": "Q",  # 대표 사진이 있는 장소를 최근 수정 순으로
            "contentTypeId": place_type,
            "lDongRegnCd": region,
        },
    )
    places = []
    for row in rows[:MAX_PLACES]:
        if not row.get("contentid") or not row.get("title"):
            continue
        address = " ".join(part for part in (row.get("addr1"), row.get("addr2")) if part)
        image = (row.get("firstimage") or "").replace("http://", "https://", 1)
        x, y = _position(row)
        places.append(
            {
                "id": str(row["contentid"]),
                "name": row["title"],
                "address": address,
                "image": image or None,
                "x": x,
                "y": y,
            }
        )
    return places
