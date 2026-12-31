# 머물지도

지역과 장소 종류를 고르면, 가 볼 만한 곳을 이유와 함께 알려 주는 여행지 추천 웹 서비스입니다.

- 배포 주소: https://2nd1-1.uxdbea.com
- 배포 구조: 화면(`frontend/`)은 GitHub Pages가, 서버(`app.py`)는 Cloudflare Workers가 맡고, 둘 다 위 주소 하나에서 동작합니다. `/api/` 로 시작하는 요청만 서버로 갑니다.
- 자동 배포: `main` 브랜치에 변경을 올리면 화면은 GitHub Actions가, 서버는 Cloudflare Workers Builds가 다시 배포합니다.
