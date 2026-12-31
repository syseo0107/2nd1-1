# 머물지도

지역과 장소 종류를 고르면, 가 볼 만한 곳을 이유와 함께 알려 주는 여행지 추천 웹 서비스입니다.

- 배포 주소: https://2nd1-1.uxdbea.com
- 배포 구조: 화면(`frontend/`)은 GitHub Pages가, 서버(`app.py`)는 Cloudflare Workers가 맡고, 둘 다 위 주소 하나에서 동작합니다. `/api/` 로 시작하는 요청만 서버로 갑니다.
- 자동 배포: `main` 브랜치에 변경을 올리면 화면은 GitHub Actions가, 서버는 Cloudflare Workers Builds가 다시 배포합니다.
- LLM 모델: `claude-haiku-4` (Anthropic Claude, Codyssey가 제공하는 Anthropic 방식 API로 호출)
- 장소 데이터: [한국관광공사 국문 관광정보 서비스](https://www.data.go.kr/data/15101578/openapi.do) (TourAPI)

## 사용 방법

1. 배포 주소로 접속합니다. 설치나 로그인은 필요 없습니다.
2. 지역과 장소 종류를 고릅니다.
3. 추천 이유 말투를 "차분한 에디터"와 "신난 친구" 중에서 고릅니다.
4. "찾기"를 누르면 장소 최대 6곳과 추천 이유가 나옵니다.

## 환경변수

배포 서비스의 환경변수에 아래 이름으로 등록합니다. 값은 저장소에 적지 않습니다.

| 이름 | 용도 |
|---|---|
| `TOUR_API_KEY` | 공공데이터포털에서 발급한 TourAPI 인증키 |
| `ANTHROPIC_API_KEY` | Codyssey에서 받은 Anthropic 방식 API 키 (Claude 호출용) |
| `KAKAO_REST_API_KEY` | 카카오 디벨로퍼스 앱의 REST API 키 (가까운 지하철역 찾기) |

## 내 컴퓨터에서 실행

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # .env 를 열어 키 두 개를 채웁니다
uvicorn app:app --reload
```

http://localhost:8000 에서 화면이, http://localhost:8000/api/ping 에서 `{"status":"ok"}` 가 나오면 정상입니다.

테스트는 `pip install pytest` 후 `python -m pytest` 로 실행합니다. 외부 API를 부르지 않아 키가 없어도 됩니다.

## 구조

| 위치 | 역할 |
|---|---|
| `frontend/` | 화면. 같은 주소의 `/api/` 경로만 호출 |
| `app.py` | 서버 시작 파일과 `/api/` 경로 |
| `core/places.py` | TourAPI 호출 |
| `core/reasons.py` | Claude 호출과 말투 정의 |
| `core/nearby.py` | 카카오 로컬 API 호출 (가까운 지하철역) |
| `core/http.py` | 외부 API 요청 공통 함수 |
| `prompts/reason.txt` | 추천 이유 프롬프트 |
| [기획서.md](기획서.md) | 서비스 기획 |
| [제작검증기록.md](제작검증기록.md) | 제작 과정과 확인 기록 |

| API 경로 | 응답 |
|---|---|
| `/api/ping` | 서버 상태 |
| `/api/options` | 지역, 장소 종류, 말투 목록 |
| `/api/recommend?region=&type=&tone=` | 장소 목록과 추천 이유 |
