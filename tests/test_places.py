"""TourAPI 응답을 흉내 내어 서버의 성공·0건·실패 처리를 확인한다. 실제 API는 부르지 않는다."""

import httpx
import pytest
from fastapi.testclient import TestClient

import app as server
from core import places, reasons

client = TestClient(server.app)
URL = "/api/recommend?region=11&type=12&tone=editor"


def tour_response(items):
    return {"response": {"header": {"resultCode": "0000"}, "body": {"items": items}}}


def row(number):
    return {
        "contentid": str(number),
        "title": f"장소{number}",
        "addr1": "서울특별시 종로구",
        "addr2": "",
        "firstimage": "http://tong.visitkorea.or.kr/a.jpg",
    }


@pytest.fixture
def tour(monkeypatch):
    """TourAPI가 돌려줄 응답을 정한다."""
    monkeypatch.setenv("TOUR_API_KEY", "abc%2Bdef%3D%3D")
    calls = []

    def set_reply(reply):
        def fake_get(url, params, timeout):
            calls.append((url, params))
            if isinstance(reply, Exception):
                raise reply
            return reply

        monkeypatch.setattr(places.httpx, "get", fake_get)
        return calls

    return set_reply


def test_success_is_cut_to_limit(tour, monkeypatch):
    monkeypatch.setattr(reasons, "_generate", lambda prompt: "[]")
    calls = tour(httpx.Response(200, json=tour_response({"item": [row(n) for n in range(1, 10)]})))
    body = client.get(URL).json()
    assert len(body["items"]) == places.MAX_PLACES
    assert body["items"][0]["name"] == "장소1"
    assert body["items"][0]["image"].startswith("https://")
    assert "id" not in body["items"][0]
    params = calls[0][1]
    assert params["serviceKey"] == "abc+def=="
    assert (params["lDongRegnCd"], params["contentTypeId"]) == ("11", "12")


def test_no_result(tour):
    tour(httpx.Response(200, json=tour_response("")))
    response = client.get(URL)
    assert response.status_code == 200
    assert response.json()["items"] == []
    assert "error" not in response.json()


@pytest.mark.parametrize(
    "reply",
    [
        httpx.ConnectTimeout("serviceKey=secret"),
        httpx.Response(401, text="Unauthorized"),
        # 등록되지 않은 키로 실제 호출했을 때 받은 모양 (HTTP 403)
        httpx.Response(
            403,
            json={"OpenAPI_ServiceResponse": {"cmmMsgHeader": {"errMsg": "SERVICE_KEY_IS_NOT_REGISTERED_ERROR"}}},
        ),
        httpx.Response(200, text="<OpenAPI_ServiceResponse>SERVICE_KEY_IS_NOT_REGISTERED_ERROR"),
        httpx.Response(200, json={"resultCode": "10", "resultMsg": "INVALID_REQUEST_PARAMETER_ERROR"}),
        httpx.Response(200, json={"response": {"header": {"resultCode": "22"}, "body": {}}}),
    ],
)
def test_failure_is_reported(tour, reply):
    tour(reply)
    response = client.get(URL)
    assert response.status_code == 502
    assert response.json() == {"items": [], "error": server.PLACES_FAILED}


def test_missing_key(monkeypatch):
    monkeypatch.setenv("TOUR_API_KEY", "")
    assert client.get(URL).status_code == 502
    assert client.get("/api/options").status_code == 502


def test_options(tour):
    tour(httpx.Response(200, json=tour_response({"item": [{"code": "11", "name": "서울특별시"}]})))
    body = client.get("/api/options").json()
    assert body["regions"] == [{"code": "11", "name": "서울특별시"}]
    assert {"code": "12", "name": "관광지"} in body["types"]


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
