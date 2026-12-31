"""LLM 응답을 흉내 내어 추천 이유 연결과 실패 처리를 확인한다. 실제 LLM은 부르지 않는다."""

import json

import pytest
from fastapi.testclient import TestClient

import app as server
from core import places, reasons

client = TestClient(server.app)
FOUND = [
    {"id": "1", "name": "가 공원", "address": "서울특별시 종로구", "image": None},
    {"id": "2", "name": "나 미술관", "address": "서울특별시 중구", "image": None},
]


@pytest.fixture(autouse=True)
def found(monkeypatch):
    monkeypatch.setattr(places, "fetch_places", lambda region, place_type: FOUND)


def ask(tone="editor"):
    response = client.get(f"/api/recommend?region=11&type=12&tone={tone}")
    assert response.status_code == 200
    return response.json()


def test_reasons_follow_place_id(monkeypatch):
    prompts = []

    def fake(prompt):
        prompts.append(prompt)
        # 순서가 바뀌고 목록에 없는 장소가 섞인 응답
        return json.dumps([{"id": "2", "reason": "나 이유"}, {"id": "9", "reason": "없는 곳"}, {"id": "1", "reason": "가 이유"}])

    monkeypatch.setattr(reasons, "_generate", fake)
    body = ask()
    assert [item["reason"] for item in body["items"]] == ["가 이유", "나 이유"]
    assert "notice" not in body
    assert len(prompts) == 1
    assert "가 공원" in prompts[0] and "나 미술관" in prompts[0]


def test_tone_changes_prompt(monkeypatch):
    prompts = [reasons.build_prompt(FOUND, "관광지", tone) for tone in reasons.TONES]
    assert prompts[0] != prompts[1]
    assert all("{tone}" not in p and "{places}" not in p for p in prompts)


def test_partial_reasons(monkeypatch):
    monkeypatch.setattr(reasons, "_generate", lambda prompt: '[{"id": "1", "reason": "가 이유"}]')
    body = ask()
    assert [item["reason"] for item in body["items"]] == ["가 이유", None]
    assert body["notice"] == server.REASONS_FAILED


@pytest.mark.parametrize("reply", ["", "이유: 좋아요", '{"id": 1}'])
def test_unreadable_answer_keeps_places(monkeypatch, reply):
    monkeypatch.setattr(reasons, "_generate", lambda prompt: reply)
    body = ask()
    assert [item["name"] for item in body["items"]] == ["가 공원", "나 미술관"]
    assert [item["reason"] for item in body["items"]] == [None, None]
    assert body["notice"] == server.REASONS_FAILED


def test_missing_key_keeps_places(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    assert len(ask()["items"]) == 2
