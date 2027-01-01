"""Claude 호출. 장소 목록 전체를 한 번에 보내 추천 이유 문장만 받는다."""

import json
import logging
import os
import re
from pathlib import Path

import anthropic

log = logging.getLogger("uvicorn.error")

# Codyssey가 제공하는 Anthropic 방식 API 주소. 공식 라이브러리(anthropic)가 이 주소로 요청을 보낸다.
BASE_URL = "https://copa.codyssey.kr"
# 이 주소에서 동작을 확인한 요청 버전. 라이브러리 기본값 대신 이 값을 보낸다.
API_VERSION = "2023-06-01"
MODEL = "claude-haiku-4"
# 장소 6곳에 한 문장씩이면 수백 토큰이다. 문장이 길어져도 잘리지 않게 넉넉히 둔다.
MAX_TOKENS = 2000
TIMEOUT_SECONDS = 15

# 실행 위치가 달라도 찾을 수 있게 이 파일 위치를 기준으로 경로를 정한다.
PROMPT_FILE = Path(__file__).resolve().parent.parent / "prompts" / "reason.txt"

TONES = {
    "editor": {
        "name": "차분한 에디터",
        "guide": "여행 잡지 에디터가 조용히 권하는 존댓말. '~해요', '~하세요', '~이에요'처럼 해요체로 끝내고 '~습니다'와 느낌표는 쓰지 않는다.",
    },
    "friend": {
        "name": "신난 친구",
        "guide": "친한 친구에게 신나서 권하는 반말. '~야', '~거든', '~해 봐', '~겠어'처럼 말로 하는 반말로 끝내고 느낌표를 한 번 쓴다. '~다', '~보인다' 같은 글말투로 끝내지 않는다. 직접 다녀온 것처럼 쓰지 않는다.",
    },
}


class ReasonsError(Exception):
    """LLM에서 추천 이유를 받지 못했다."""


def build_prompt(places: list[dict], type_name: str, tone: str, stations: dict | None = None) -> str:
    """stations: {장소 id: {name, distance}}. 가까운 지하철역을 받은 장소에만 역 정보를 붙인다."""
    # LLM에는 이유를 쓰는 데 필요한 값만 보낸다.
    # id는 장소 데이터 API의 긴 번호 대신 1부터 매긴 순번을 보낸다. 긴 번호는 LLM이 옮겨 적다가 틀린 적이 있다.
    listed = []
    for number, p in enumerate(places, start=1):
        item = {"id": str(number), "name": p["name"], "address": p["address"], "type": type_name}
        station = (stations or {}).get(p["id"])
        if station:
            item["station"] = station["name"]
            item["distance_m"] = station["distance"]
        listed.append(item)
    template = PROMPT_FILE.read_text(encoding="utf-8")
    return template.replace("{tone}", TONES[tone]["guide"]).replace(
        "{places}", json.dumps(listed, ensure_ascii=False)
    )


async def _generate(prompt: str) -> str:
    key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not key:
        raise ReasonsError("환경변수 ANTHROPIC_API_KEY가 없음")
    try:
        async with anthropic.AsyncAnthropic(
            api_key=key,
            base_url=BASE_URL,
            timeout=TIMEOUT_SECONDS,
            max_retries=1,
            # 이 주소에서 동작을 확인한 방식대로 키를 x-api-key 헤더로도 보낸다.
            default_headers={"anthropic-version": API_VERSION, "x-api-key": key},
        ) as client:
            message = await client.messages.create(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                messages=[{"role": "user", "content": prompt}],
            )
    except anthropic.APITimeoutError:
        raise ReasonsError("응답 시간 초과") from None
    except anthropic.APIConnectionError:
        raise ReasonsError("연결 실패") from None
    except anthropic.APIStatusError as exc:
        raise ReasonsError(f"HTTP {exc.status_code}") from None

    # 길이 제한에 걸려 잘렸거나 거절된 답변은 쓰지 않는다.
    if message.stop_reason in ("max_tokens", "refusal"):
        raise ReasonsError(f"답변이 끝까지 오지 않음: {message.stop_reason}")
    return "".join(block.text for block in message.content if block.type == "text")


# JSON 규칙에 어긋난 답에서 {"id": ..., "reason": "..."} 한 덩어리를 찾는다.
ITEM = re.compile(r'\{\s*"id"\s*:\s*"?([^",}\s]+)"?\s*,\s*"reason"\s*:\s*"(.*?)"\s*\}', re.DOTALL)
# 한국어 문장에 섞여 나온 가나와 한자. LLM이 낱말 가운데를 가나로 쓴 적이 있다(예: "펜ション").
# 히라가나, 가타카나(반각 포함), 한자를 찾는다. 가운뎃점(・)은 한국어 글에도 쓰이므로 넣지 않는다.
OTHER_SCRIPT = re.compile(
    "[\u3041-\u3096\u309d-\u309f\u30a1-\u30fa\u30fc-\u30ff\u31f0-\u31ff\uff66-\uff9f"
    "\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]"
)
# 로그에 남기는 답변 길이. 원인을 찾을 만큼만 남긴다.
LOG_HEAD = 300
# 빠진 장소가 있을 때는 답변 전체를 봐야 하므로 더 길게 남긴다. 답변에는 장소 번호와 추천 이유만 있다.
LOG_WHOLE = 1500


def parse_answer(text: str) -> list:
    """답변에서 추천 이유 목록을 꺼낸다. 앞뒤에 설명이나 코드 표시가 붙어 있어도 읽는다.

    LLM이 배열을 한 번 쓰고 고친 배열을 또 붙이는 일이 있다. 배열을 모두 읽어 차례대로 이어 붙이고,
    같은 장소가 두 번 나오면 뒤에 쓴 문장이 쓰이게 한다.
    """
    decoder = json.JSONDecoder()
    answers, arrays = [], 0
    index = text.find("[")
    while index != -1:
        try:
            value, stop = decoder.raw_decode(text, index)
        except ValueError:
            index = text.find("[", index + 1)
            continue
        if isinstance(value, list):
            answers.extend(value)
            arrays += 1
        index = text.find("[", stop)
    if arrays == 1:
        return answers
    if arrays > 1:
        log.warning("추천 이유 답변에 배열이 %d개라 이어서 읽음. 답변 앞부분: %r", arrays, text[:LOG_HEAD])
        return answers

    # 문장 안에 큰따옴표를 그대로 쓰는 등 JSON 규칙에 어긋난 답. 장소별로 id와 reason만 골라 읽는다.
    found = [
        {"id": m.group(1), "reason": m.group(2).replace('\\"', '"').replace("\\n", " ")}
        for m in ITEM.finditer(text)
    ]
    if not found:
        raise ValueError("답변에서 추천 이유를 찾지 못함")
    log.warning("추천 이유 답변이 JSON 규칙에 어긋나 장소별로 골라 읽음. 답변 앞부분: %r", text[:LOG_HEAD])
    return found


async def fetch_reasons(
    places: list[dict], type_name: str, tone: str, stations: dict | None = None
) -> dict[str, str]:
    """{장소 id: 추천 이유}. 목록에 없는 id, 빈 문장, 가나나 한자가 섞인 문장은 버린다."""
    # 어떤 이유로 실패해도 장소 목록은 보여 줘야 하므로 한 가지 오류로 모은다.
    try:
        text = await _generate(build_prompt(places, type_name, tone, stations))
    except ReasonsError:
        raise
    except Exception as exc:
        raise ReasonsError(type(exc).__name__) from None
    try:
        answers = parse_answer(text)
    except Exception as exc:
        # 답은 왔는데 읽지 못했다. 원인을 찾을 수 있게 답변 앞부분을 함께 남긴다.
        raise ReasonsError(f"{type(exc).__name__}. 답변 앞부분: {text[:LOG_HEAD]!r}") from None

    # 답의 id는 build_prompt 에서 보낸 순번이다. 순번을 장소 번호로 되돌린다. 목록에 없는 순번은 버린다.
    by_number = {str(number): place["id"] for number, place in enumerate(places, start=1)}
    reasons = {}
    for answer in answers:
        if not isinstance(answer, dict):
            continue
        place_id = by_number.get(str(answer.get("id", "")).strip())
        reason = answer.get("reason")
        if place_id and isinstance(reason, str) and reason.strip():
            reasons[place_id] = reason.strip()

    # 가나나 한자가 섞인 문장은 화면에 내지 않는다. 그 장소는 추천 이유를 받지 못한 것으로 다룬다.
    # 장소 이름이나 주소에 있는 글자는 받은 정보를 옮긴 것이므로 그대로 둔다.
    mixed = []
    for number, place in enumerate(places, start=1):
        reason = reasons.get(place["id"], "")
        own = f"{place['name']}{place['address']}"
        if any(letter not in own for letter in OTHER_SCRIPT.findall(reason)):
            del reasons[place["id"]]
            mixed.append(str(number))
    if mixed:
        log.warning(
            "추천 이유에 가나나 한자가 섞여 쓰지 않은 장소 %d곳 (순번 %s). 답변: %r",
            len(mixed), ", ".join(mixed), text[:LOG_WHOLE],
        )

    missing = [
        number for number, place_id in by_number.items() if place_id not in reasons and number not in mixed
    ]
    if missing:
        # 답은 읽었는데 추천 이유가 빠진 장소가 있다. 왜 빠졌는지 볼 수 있게 답변을 남긴다.
        log.warning("추천 이유가 빠진 장소 %d곳 (순번 %s). 답변: %r", len(missing), ", ".join(missing), text[:LOG_WHOLE])
    return reasons
