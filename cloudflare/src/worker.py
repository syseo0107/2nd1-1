"""Cloudflare Workers 입구.

요청이 오면 Workers에 등록된 환경변수(Secret)를 os.environ 으로 옮기고,
저장소 루트의 FastAPI 앱(app.py)에 요청을 그대로 넘긴다.
app.py, core/, prompts/ 는 배포할 때 build.sh 가 이 폴더로 복사한다.
"""

import os

from workers import WorkerEntrypoint, asgi

from app import app

# 서버 코드가 os.environ 에서 이름으로 읽는 환경변수.
ENV_NAMES = ("TOUR_API_KEY", "ANTHROPIC_API_KEY", "KAKAO_REST_API_KEY")


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        for name in ENV_NAMES:
            value = getattr(self.env, name, None)
            if isinstance(value, str) and value:
                os.environ[name] = value
        return await asgi.fetch(app, request, self.env, self.ctx)
