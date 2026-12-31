"""Gemini 호출. 장소 목록 전체를 한 번에 보내 추천 이유 문장만 받는다."""

import json
import os
from pathlib import Path

from google import genai
from google.genai import types
from pydantic import BaseModel, TypeAdapter

MODEL = "gemini-3.5-flash-lite"
TIMEOUT_MS = 20_000

# 실행 위치가 달라도 찾을 수 있게 이 파일 위치를 기준으로 경로를 정한다.
PROMPT_FILE = Path(__file__).resolve().parent.parent / "prompts" / "reason.txt"

TONES = {
    "editor": {
        "name": "차분한 에디터",
        "guide": "여행 잡지 에디터가 조용히 권하는 존댓말. '~해요', '~하세요'로 끝내고 느낌표는 쓰지 않는다.",
    },
    "friend": {
        "name": "신난 친구",
        "guide": "먼저 다녀온 친구가 신나서 알려 주는 반말. '~야', '~거든', '~해 봐'로 끝내고 느낌표를 한 번 쓴다.",
    },
}


class Reason(BaseModel):
    id: str
    reason: str


REASONS = TypeAdapter(list[Reason])


class ReasonsError(Exception):
    """LLM에서 추천 이유를 받지 못했다."""


def build_prompt(places: list[dict], type_name: str, tone: str) -> str:
    # LLM에는 이유를 쓰는 데 필요한 값만 보낸다.
    listed = [
        {"id": p["id"], "name": p["name"], "address": p["address"], "type": type_name}
        for p in places
    ]
    template = PROMPT_FILE.read_text(encoding="utf-8")
    return template.replace("{tone}", TONES[tone]["guide"]).replace(
        "{places}", json.dumps(listed, ensure_ascii=False)
    )


def _generate(prompt: str) -> str:
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        raise ReasonsError("환경변수 GEMINI_API_KEY가 없음")
    client = genai.Client(api_key=key, http_options=types.HttpOptions(timeout=TIMEOUT_MS))
    response = client.models.generate_content(
        model=MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=list[Reason],
        ),
    )
    return response.text or ""


def fetch_reasons(places: list[dict], type_name: str, tone: str) -> dict[str, str]:
    """{장소 id: 추천 이유}. 목록에 없는 id와 빈 문장은 버린다."""
    try:
        answers = REASONS.validate_json(_generate(build_prompt(places, type_name, tone)))
    except ReasonsError:
        raise
    except Exception as exc:
        # 어떤 이유로 실패해도 장소 목록은 보여 줘야 하므로 한 가지 오류로 모은다.
        status = getattr(exc, "code", "")
        raise ReasonsError(f"{type(exc).__name__} {status}".strip()) from None

    known = {place["id"] for place in places}
    return {a.id: a.reason.strip() for a in answers if a.id in known and a.reason.strip()}
