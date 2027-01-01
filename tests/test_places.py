"""TourAPI 응답을 흉내 내어 서버의 성공·0건·실패 처리를 확인한다. 실제 API는 부르지 않는다."""

import asyncio
import json

import httpx2
import pytest
from fastapi.testclient import TestClient

import app as server
from core import http, places, reasons

client = TestClient(server.app)
URL = "/api/recommend?region=11&type=12&tone=editor"


def ok(data):
    """HTTP 200과 JSON 본문."""
    return 200, json.dumps(data, ensure_ascii=False)


def tour_response(items):
    return ok({"response": {"header": {"resultCode": "0000"}, "body": {"items": items}}})


def row(number):
    return {
        "contentid": str(number),
        "title": f"장소{number}",
        "addr1": "서울특별시 종로구",
        "addr2": "",
        "firstimage": "http://tong.visitkorea.or.kr/a.jpg",
    }


@pytest.fixture(autouse=True)
def nothing_kept(monkeypatch):
    """테스트마다 서버가 시도 목록을 받은 적이 없는 상태에서 시작한다."""
    monkeypatch.setattr(places, "_kept", {"regions": None, "at": 0.0})


@pytest.fixture
def tour(monkeypatch):
    """TourAPI가 돌려줄 응답을 정한다."""
    monkeypatch.setenv("TOUR_API_KEY", "abc%2Bdef%3D%3D")
    calls = []

    def set_reply(reply):
        async def fake_get(url, *, params=None, headers=None, timeout):
            calls.append((url, params))
            if isinstance(reply, Exception):
                raise reply
            return reply

        monkeypatch.setattr(http, "get_text", fake_get)
        return calls

    return set_reply


def test_success_is_cut_to_limit(tour, monkeypatch):
    async def no_reasons(prompt):
        return "[]"

    monkeypatch.setattr(reasons, "_generate", no_reasons)
    calls = tour(tour_response({"item": [row(n) for n in range(1, 10)]}))
    body = client.get(URL).json()
    assert len(body["items"]) == places.MAX_PLACES
    assert body["items"][0]["name"] == "장소1"
    assert body["items"][0]["image"].startswith("https://")
    assert "id" not in body["items"][0]
    params = calls[0][1]
    assert params["serviceKey"] == "abc+def=="
    assert (params["lDongRegnCd"], params["contentTypeId"]) == ("11", "12")


def test_no_result(tour):
    tour(tour_response(""))
    response = client.get(URL)
    assert response.status_code == 200
    assert response.json()["items"] == []
    assert "error" not in response.json()


@pytest.mark.parametrize(
    "reply",
    [
        http.HttpError("ConnectTimeout"),
        (401, "Unauthorized"),
        # 등록되지 않은 키로 실제 호출했을 때 받은 모양 (HTTP 403)
        (403, '{"OpenAPI_ServiceResponse": {"cmmMsgHeader": {"errMsg": "SERVICE_KEY_IS_NOT_REGISTERED_ERROR"}}}'),
        (200, "<OpenAPI_ServiceResponse>SERVICE_KEY_IS_NOT_REGISTERED_ERROR"),
        ok({"resultCode": "10", "resultMsg": "INVALID_REQUEST_PARAMETER_ERROR"}),
        ok({"response": {"header": {"resultCode": "22"}, "body": {}}}),
    ],
)
def test_failure_is_reported(tour, reply):
    tour(reply)
    response = client.get(URL)
    assert response.status_code == 502
    assert response.json() == {"items": [], "error": server.PLACES_FAILED}


SNAPSHOT = [{"code": code, "name": name} for code, name in places.REGIONS_SNAPSHOT]


def test_missing_key(monkeypatch):
    monkeypatch.setenv("TOUR_API_KEY", "")
    # 장소를 찾을 때는 실패를 알린다. 조건 목록은 코드에 적어 둔 시도 목록으로 준다.
    assert client.get(URL).status_code == 502
    response = client.get("/api/options")
    assert response.status_code == 200
    assert response.json()["regions"] == SNAPSHOT
    # 시도 목록을 받지 못한 것도 화면에 알린다.
    assert response.json()["notice"] == server.REGIONS_KEPT


def test_options(tour):
    tour(tour_response({"item": [{"code": "11", "name": "서울특별시"}]}))
    response = client.get("/api/options")
    body = response.json()
    assert body["regions"] == [{"code": "11", "name": "서울특별시"}]
    assert {"code": "12", "name": "관광지"} in body["types"]
    assert {"code": "editor", "name": "차분한 에디터"} in body["tones"]
    assert "notice" not in body
    assert response.headers["cache-control"] == f"public, max-age={server.OPTIONS_MAX_AGE}"


def test_region_list_is_kept(tour):
    calls = tour(tour_response({"item": [{"code": "11", "name": "서울특별시"}]}))
    first = client.get("/api/options").json()
    second = client.get("/api/options").json()
    assert first["regions"] == second["regions"] == [{"code": "11", "name": "서울특별시"}]
    # 받아 둔 동안에는 장소 데이터 API를 다시 부르지 않는다.
    assert len(calls) == 1

    # 받아 둔 시간이 지나면 다시 부른다.
    places._kept["at"] -= places.REGIONS_KEEP_SECONDS + 1
    client.get("/api/options")
    assert len(calls) == 2


def test_last_region_list_is_used_on_failure(tour):
    tour(tour_response({"item": [{"code": "11", "name": "서울특별시"}]}))
    client.get("/api/options")
    places._kept["at"] -= places.REGIONS_KEEP_SECONDS + 1

    calls = tour(http.HttpError("ConnectTimeout"))
    before = len(calls)
    response = client.get("/api/options")
    assert response.status_code == 200
    assert response.json()["regions"] == [{"code": "11", "name": "서울특별시"}]
    assert response.json()["notice"] == server.REGIONS_KEPT
    assert response.headers["cache-control"] == "no-store"
    # 실패는 기억하지 않는다. 다음 요청에서 다시 부른다.
    client.get("/api/options")
    assert len(calls) - before == 2


@pytest.mark.parametrize(
    "reply",
    [
        http.HttpError("ConnectTimeout"),
        (401, "Unauthorized"),
        ok({"response": {"header": {"resultCode": "22"}, "body": {}}}),
        tour_response(""),
    ],
)
def test_written_region_list_is_used_when_none_was_received(tour, reply):
    tour(reply)
    response = client.get("/api/options")
    assert response.status_code == 200
    body = response.json()
    assert body["regions"] == SNAPSHOT
    assert len(body["regions"]) == 16 and body["regions"][0] == {"code": "11", "name": "서울특별시"}
    assert body["types"] and body["tones"]
    assert body["notice"] == server.REGIONS_KEPT
    assert response.headers["cache-control"] == "no-store"

    # 호출이 다시 되면 새로 받은 목록을 안내 없이 준다.
    tour(tour_response({"item": [{"code": "50", "name": "제주특별자치도"}]}))
    assert client.get("/api/options").json() == {
        "regions": [{"code": "50", "name": "제주특별자치도"}],
        "types": body["types"],
        "tones": body["tones"],
    }


def test_odd_response_is_logged_without_the_key(tour, caplog):
    # 정상이 아닌 응답은 앞부분을 로그에 남긴다. 인증키가 들어 있어도 로그에는 남기지 않는다.
    tour(ok({"OpenAPI_ServiceResponse": {"cmmMsgHeader": {"returnAuthMsg": "ERROR abc+def== abc%2Bdef%3D%3D"}}}))
    response = client.get(URL)
    assert response.status_code == 502
    assert response.json() == {"items": [], "error": server.PLACES_FAILED}
    assert "returnAuthMsg" in caplog.text
    assert "abc+def==" not in caplog.text and "abc%2Bdef%3D%3D" not in caplog.text


def test_coordinates_are_checked():
    assert places._position({"mapx": "126.97", "mapy": "37.57"}) == (126.97, 37.57)
    assert places._position({"mapx": "0", "mapy": "0"}) == (None, None)
    assert places._position({"mapx": "", "mapy": None}) == (None, None)
    assert places._position({}) == (None, None)


def test_bad_condition():
    assert client.get("/api/recommend?region=abc&type=12&tone=editor").status_code == 400
    assert client.get("/api/recommend?region=11&type=99&tone=editor").status_code == 400
    assert client.get("/api/recommend?region=11&type=12&tone=x").status_code == 400


def test_unknown_addresses():
    api = client.get("/api/nothing")
    assert api.status_code == 404
    assert api.headers["content-type"].startswith("application/json")

    page = client.get("/nothing")
    assert page.status_code == 404
    assert "주소를 찾을 수 없습니다" in page.text

    assert client.get("/about.html").status_code == 200
    assert client.get("/api/ping").json() == {"status": "ok"}


@pytest.fixture
def outside(monkeypatch):
    """외부로 나가는 요청을 가로채 정해 둔 응답을 돌려준다."""
    requests = []

    def set_reply(reply):
        def handler(request):
            requests.append(request)
            if isinstance(reply, Exception):
                raise reply
            return reply

        real = httpx2.AsyncClient
        monkeypatch.setattr(
            http.httpx2, "AsyncClient", lambda **options: real(transport=httpx2.MockTransport(handler), **options)
        )
        return requests

    return set_reply


def test_get_text_returns_status_and_body(outside):
    requests = outside(httpx2.Response(200, text="본문"))
    result = asyncio.run(http.get_text("https://example.com/a", params={"serviceKey": "abc+def=="}, timeout=3))
    assert result == (200, "본문")
    assert str(requests[0].url) == "https://example.com/a?serviceKey=abc%2Bdef%3D%3D"


def test_get_text_error_hides_address(outside):
    outside(httpx2.ConnectTimeout("https://example.com/a?serviceKey=secret"))
    with pytest.raises(http.HttpError) as caught:
        asyncio.run(http.get_text("https://example.com/a", params={"serviceKey": "secret"}, timeout=3))
    assert str(caught.value) == "ConnectTimeout"
