"""카카오 로컬 API 응답을 흉내 내어 가까운 지하철역 표시와 실패 처리를 확인한다. 실제 API는 부르지 않는다."""

import json

import pytest
from fastapi.testclient import TestClient

import app as server
from core import http, nearby, places, reasons

client = TestClient(server.app)
URL = "/api/recommend?region=11&type=12&tone=editor"
FOUND = [
    {"id": "2611575", "name": "가 공원", "address": "서울특별시 종로구", "image": None, "x": 126.97, "y": 37.57},
    {"id": "2761662", "name": "나, 미술관", "address": "서울특별시 중구", "image": None, "x": None, "y": None},
]
STATION = {"documents": [{"place_name": "경복궁역 3호선", "distance": "412", "x": "126.97", "y": "37.57"}]}
# LLM에 보낸 프롬프트. 역 정보가 추천 이유에 쓰이는지 확인한다.
prompts = []


@pytest.fixture
def kakao(monkeypatch):
    """장소 목록과 LLM은 고정하고, 카카오가 돌려줄 응답을 정한다."""
    monkeypatch.setenv("KAKAO_REST_API_KEY", "test-key")

    async def found(region, place_type):
        return FOUND

    async def written(prompt):
        prompts.append(prompt)
        return '[{"id": "1", "reason": "가 이유"}, {"id": "2", "reason": "나 이유"}]'

    monkeypatch.setattr(places, "fetch_places", found)
    monkeypatch.setattr(reasons, "_generate", written)
    calls = []
    prompts.clear()

    def set_reply(reply):
        async def fake_get(url, *, params=None, headers=None, timeout):
            calls.append({"url": url, "params": params, "headers": headers})
            if isinstance(reply, Exception):
                raise reply
            return reply

        monkeypatch.setattr(http, "get_text", fake_get)
        return calls

    return set_reply


def test_station_is_added(kakao):
    calls = kakao((200, json.dumps(STATION, ensure_ascii=False)))
    items = client.get(URL).json()["items"]
    assert items[0]["station"] == {"name": "경복궁역 3호선", "distance": 412}
    assert items[0]["map_url"] == "https://map.kakao.com/link/map/%EA%B0%80%20%EA%B3%B5%EC%9B%90,37.57,126.97"

    # 좌표가 없는 장소는 카카오를 부르지 않고 이름 검색 주소를 쓴다.
    assert items[1]["station"] is None
    assert items[1]["map_url"] == "https://map.kakao.com/link/search/%EB%82%98%20%20%EB%AF%B8%EC%88%A0%EA%B4%80"
    assert len(calls) == 1
    assert calls[0]["url"] == nearby.SEARCH_URL
    assert calls[0]["headers"] == {"Authorization": "KakaoAK test-key"}
    assert (calls[0]["params"]["x"], calls[0]["params"]["y"]) == (126.97, 37.57)
    assert calls[0]["params"]["category_group_code"] == "SW8"


def test_station_goes_to_llm(kakao):
    kakao((200, json.dumps(STATION, ensure_ascii=False)))
    client.get(URL)
    assert len(prompts) == 1
    sent = json.loads(prompts[0].rsplit("장소 목록: ", 1)[1])
    # 역을 받은 장소에만 역 이름과 거리가 붙는다. 좌표는 보내지 않고, id는 순번으로 보낸다.
    assert sent[0] == {
        "id": "1",
        "name": "가 공원",
        "address": "서울특별시 종로구",
        "type": "관광지",
        "station": "경복궁역 3호선",
        "distance_m": 412,
    }
    assert sent[1] == {"id": "2", "name": "나, 미술관", "address": "서울특별시 중구", "type": "관광지"}


def test_no_station_nearby(kakao):
    kakao((200, '{"documents": []}'))
    body = client.get(URL).json()
    assert body["items"][0]["station"] is None
    assert "notice" not in body


@pytest.mark.parametrize(
    "reply",
    [
        http.HttpError("ConnectTimeout"),
        (401, '{"errorType": "AccessDeniedError", "message": "cannot find Authorization : KakaoAK header"}'),
        (200, "<html>"),
        (200, '{"documents": [{"place_name": "역"}]}'),
    ],
)
def test_kakao_failure_keeps_places_and_reasons(kakao, reply):
    kakao(reply)
    response = client.get(URL)
    assert response.status_code == 200
    body = response.json()
    assert [item["reason"] for item in body["items"]] == ["가 이유", "나 이유"]
    assert [item["station"] for item in body["items"]] == [None, None]
    assert "error" not in body and "notice" not in body
    # 역 정보를 받지 못해도 추천 이유는 역 정보 없이 한 번 요청한다.
    assert len(prompts) == 1 and '"station"' not in prompts[0].rsplit("장소 목록: ", 1)[1]


def test_missing_key_keeps_places(kakao, monkeypatch):
    calls = kakao((200, json.dumps(STATION)))
    monkeypatch.setenv("KAKAO_REST_API_KEY", "")
    body = client.get(URL).json()
    assert [item["name"] for item in body["items"]] == ["가 공원", "나, 미술관"]
    assert body["items"][0]["station"] is None
    assert calls == []
