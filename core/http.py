"""외부 API에 GET 요청을 보내는 공통 함수. 서버 코드에서만 쓴다."""

import httpx2


class HttpError(Exception):
    """응답을 받지 못했다. 요청 주소에 인증키가 들어갈 수 있어 오류 종류만 담는다."""


async def get_text(
    url: str, *, params: dict | None = None, headers: dict | None = None, timeout: float
) -> tuple[int, str]:
    """(상태 코드, 본문 글자)를 돌려준다. Cloudflare Workers에서는 비동기 요청만 쓸 수 있다."""
    try:
        async with httpx2.AsyncClient(timeout=timeout) as client:
            response = await client.get(url, params=params, headers=headers)
            return response.status_code, response.text
    except Exception as exc:
        # 연결 실패, 시간 초과 등. 오류 문구에는 키가 든 주소가 섞일 수 있어 종류만 남긴다.
        raise HttpError(type(exc).__name__) from None
