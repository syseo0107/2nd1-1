"""LLM 응답을 흉내 내어 추천 이유 연결과 실패 처리를 확인한다. 실제 LLM은 부르지 않는다."""

import asyncio
import json

import anthropic
import httpx2
import pytest
from fastapi.testclient import TestClient

import app as server
from core import places, reasons

client = TestClient(server.app)
# 장소 번호(id)는 장소 데이터 API가 주는 긴 숫자다. LLM에는 이 번호 대신 순번(1, 2)을 보낸다.
FOUND = [
    {"id": "2611575", "name": "가 공원", "address": "서울특별시 종로구", "image": None},
    {"id": "2761662", "name": "나 미술관", "address": "서울특별시 중구", "image": None},
]


@pytest.fixture(autouse=True)
def found(monkeypatch):
    async def fake(region, place_type):
        return FOUND

    monkeypatch.setattr(places, "fetch_places", fake)


def answer_with(monkeypatch, reply, prompts=None):
    """LLM이 돌려줄 글자를 정한다."""

    async def fake(prompt):
        if prompts is not None:
            prompts.append(prompt)
        return reply

    monkeypatch.setattr(reasons, "_generate", fake)


def ask(tone="editor"):
    response = client.get(f"/api/recommend?region=11&type=12&tone={tone}")
    assert response.status_code == 200
    return response.json()


def test_place_number_is_sent_as_order(monkeypatch):
    sent = json.loads(reasons.build_prompt(FOUND, "관광지", "editor").rsplit("장소 목록: ", 1)[1])
    assert [item["id"] for item in sent] == ["1", "2"]
    # 긴 장소 번호는 LLM에 보내지 않는다. 답에 긴 번호가 와도 순번이 아니므로 쓰지 않는다.
    assert "2611575" not in json.dumps(sent) and "2761662" not in json.dumps(sent)
    answer_with(monkeypatch, '[{"id": "1", "reason": "가 이유"}, {"id": "2611662", "reason": "나 이유"}]')
    body = ask()
    assert [item["reason"] for item in body["items"]] == ["가 이유", None]
    assert body["notice"] == server.REASONS_FAILED


def test_reasons_follow_place_id(monkeypatch):
    prompts = []
    # 순서가 바뀌고 목록에 없는 장소가 섞인 응답
    reply = json.dumps(
        [{"id": "2", "reason": "나 이유"}, {"id": "9", "reason": "없는 곳"}, {"id": "1", "reason": "가 이유"}]
    )
    answer_with(monkeypatch, reply, prompts)
    body = ask()
    assert [item["reason"] for item in body["items"]] == ["가 이유", "나 이유"]
    assert "notice" not in body
    assert len(prompts) == 1
    assert "가 공원" in prompts[0] and "나 미술관" in prompts[0]


def test_tone_changes_prompt():
    prompts = [reasons.build_prompt(FOUND, "관광지", tone) for tone in reasons.TONES]
    assert prompts[0] != prompts[1]
    assert all("{tone}" not in p and "{places}" not in p for p in prompts)


def test_answer_with_extra_text(monkeypatch):
    # 코드 표시와 설명이 붙고 id가 숫자로 온 응답
    reply = '추천 이유입니다.\n```json\n[{"id": 1, "reason": " 가 이유 "}, {"id": "2", "reason": "나 이유"}]\n```'
    answer_with(monkeypatch, reply)
    body = ask()
    assert [item["reason"] for item in body["items"]] == ["가 이유", "나 이유"]
    assert "notice" not in body


@pytest.mark.parametrize(
    "reply",
    [
        # 문장 안에 큰따옴표를 그대로 쓴 답
        '[{"id": "1", "reason": "이름처럼 "공원"을 걷기 좋아요."}, {"id": "2", "reason": "나 이유"}]',
        # 배열 뒤에 대괄호가 든 설명이 붙고 id가 숫자로 온 답
        '[{"id": 1, "reason": "이름처럼 \\"공원\\"을 걷기 좋아요."},\n {"id": 2, "reason": "나 이유"}]\n[참고] 주어진 정보만 썼습니다.',
    ],
)
def test_broken_json_is_read_by_place(monkeypatch, reply):
    answer_with(monkeypatch, reply)
    body = ask()
    assert [item["reason"] for item in body["items"]] == ['이름처럼 "공원"을 걷기 좋아요.', "나 이유"]
    assert "notice" not in body


def test_revised_answer_wins(monkeypatch):
    # 배열을 한 번 쓰고, 고친 문장만 담은 배열을 다시 붙인 답
    reply = (
        '```json\n[{"id": "1", "reason": "처음 쓴 가 이유"}, {"id": "2", "reason": "나 이유"}]\n```\n'
        '다시 확인해 고쳤습니다.\n```json\n[{"id": "1", "reason": "가 이유"}]\n```'
    )
    answer_with(monkeypatch, reply)
    body = ask()
    assert [item["reason"] for item in body["items"]] == ["가 이유", "나 이유"]
    assert "notice" not in body


def test_partial_reasons(monkeypatch):
    answer_with(monkeypatch, '[{"id": "1", "reason": "가 이유"}, {"id": "2", "reason": ""}, "이유"]')
    body = ask()
    assert [item["reason"] for item in body["items"]] == ["가 이유", None]
    assert body["notice"] == server.REASONS_FAILED


@pytest.mark.parametrize("reply", ["", "이유: 좋아요", '{"id": 1}', "[1, 2", "[가, 나]"])
def test_unreadable_answer_keeps_places(monkeypatch, reply):
    answer_with(monkeypatch, reply)
    body = ask()
    assert [item["name"] for item in body["items"]] == ["가 공원", "나 미술관"]
    assert [item["reason"] for item in body["items"]] == [None, None]
    assert body["notice"] == server.REASONS_FAILED


@pytest.mark.parametrize(
    "sentence",
    [
        "조용히 쉬기 좋은 펜ション이에요.",  # 실제로 받은 답의 모양: 낱말 가운데가 가타카나
        "景色이 좋은 곳이에요.",
        "ゆっくり 쉬어 가세요.",
    ],
)
def test_reason_with_kana_or_hanja_is_not_used(monkeypatch, sentence):
    answer_with(monkeypatch, json.dumps([{"id": "1", "reason": sentence}, {"id": "2", "reason": "나 이유"}]))
    body = ask()
    assert [item["reason"] for item in body["items"]] == [None, "나 이유"]
    assert body["notice"] == server.REASONS_FAILED


def test_letters_from_the_place_name_are_kept(monkeypatch):
    async def fake(region, place_type):
        return [{"id": "7", "name": "향교(鄕校)", "address": "서울특별시 종로구", "image": None}]

    monkeypatch.setattr(places, "fetch_places", fake)
    answer_with(monkeypatch, '[{"id": "1", "reason": "鄕校의 옛 건물을 천천히 둘러보세요."}]')
    body = ask()
    assert body["items"][0]["reason"] == "鄕校의 옛 건물을 천천히 둘러보세요."
    assert "notice" not in body

    # 가운뎃점은 한국어 글에도 쓰이므로 거르지 않는다.
    answer_with(monkeypatch, '[{"id": "1", "reason": "산책・휴식에 좋아요."}]')
    assert ask()["items"][0]["reason"] == "산책・휴식에 좋아요."


def test_missing_key_keeps_places(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    body = ask()
    assert len(body["items"]) == 2
    assert body["notice"] == server.REASONS_FAILED


def claude_reply(text, stop_reason="end_turn"):
    return {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": reasons.MODEL,
        "content": [{"type": "text", "text": text}],
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 10, "output_tokens": 10},
    }


@pytest.fixture
def claude(monkeypatch):
    """anthropic 라이브러리가 보내는 요청을 가로채 정해 둔 응답을 돌려준다."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    requests = []

    def set_reply(reply):
        def handler(request):
            requests.append(request)
            return reply

        real = anthropic.AsyncAnthropic

        def make(**options):
            transport = httpx2.MockTransport(handler)
            return real(http_client=httpx2.AsyncClient(transport=transport), **options)

        monkeypatch.setattr(reasons.anthropic, "AsyncAnthropic", make)
        return requests

    return set_reply


def test_request_goes_to_codyssey_once(claude):
    requests = claude(httpx2.Response(200, json=claude_reply("[]")))
    assert asyncio.run(reasons._generate("프롬프트")) == "[]"
    assert len(requests) == 1
    request = requests[0]
    assert str(request.url) == "https://copa.codyssey.kr/v1/messages"
    assert request.headers["x-api-key"] == "test-key"
    assert request.headers["anthropic-version"] == "2023-06-01"
    sent = json.loads(request.content)
    assert sent["model"] == reasons.MODEL
    assert sent["messages"] == [{"role": "user", "content": "프롬프트"}]


@pytest.mark.parametrize(
    "reply",
    [
        httpx2.Response(401, json={"type": "error", "error": {"type": "authentication_error", "message": "x"}}),
        httpx2.Response(400, text="Bad Request"),
        httpx2.Response(200, json=claude_reply('[{"id": "1"', stop_reason="max_tokens")),
    ],
)
def test_claude_failure_keeps_places(claude, reply):
    claude(reply)
    body = ask()
    assert len(body["items"]) == 2
    assert body["notice"] == server.REASONS_FAILED
