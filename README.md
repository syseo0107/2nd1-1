# 머물지도

지역과 장소 종류를 고르면, 가 볼 만한 곳을 이유와 함께 알려 주는 여행지 추천 웹 서비스입니다.

- 배포 주소: https://2nd1-1.uxdbea.com
- LLM 모델: `claude-haiku-4` (Anthropic Claude)

## 서비스 소개

여행지를 검색하면 장소 이름은 많이 나오지만, 왜 가 볼 만한지는 하나씩 눌러 읽어야 알 수 있습니다. 머물지도는 조건에 맞는 장소를 최대 6곳까지 한 화면에 모으고, 장소마다 추천 이유를 한 문장씩 붙여 보여 줍니다.

- 장소 이름, 주소, 사진은 한국관광공사 TourAPI가 준 값을 그대로 씁니다.
- 추천 이유는 LLM(Claude)이 장소 목록 전체를 한 번에 받아, 장소의 이름, 주소, 종류, 가까운 지하철역을 보고 씁니다. 말투는 "차분한 에디터"와 "신난 친구" 가운데 고릅니다.
- 장소마다 가장 가까운 지하철역과 직선 거리를 카카오 로컬 API로 찾아 보여 주고, 추천 이유를 쓸 때도 씁니다. 카카오맵에서 장소 위치를 열 수 있습니다.
- 추천 이유나 지하철역을 받지 못해도 장소 목록은 그대로 보여 줍니다.

## 사용 방법

1. 배포 주소로 접속합니다. 설치나 로그인은 필요 없습니다.
2. 지역과 장소 종류를 고릅니다. 지역은 지역 목록의 버튼을 누르거나 지도에서 지역을 눌러 고릅니다. 어느 쪽에서 골라도 목록과 지도에 같은 지역이 표시됩니다. 좁은 화면에서는 "지도에서 고르기"를 눌러 지도를 폅니다.
3. 추천 이유 말투를 "차분한 에디터"와 "신난 친구" 가운데 고릅니다.
4. "찾기"를 누르면 장소 최대 6곳과 추천 이유, 가까운 지하철역이 나옵니다. 좁은 화면에서는 "찾기"가 화면 아래에 붙어 있습니다.
5. "카카오맵에서 보기"를 누르면 장소 위치가 카카오맵 새 탭으로 열립니다.
6. 목록 끝의 "조건 바꿔 다시 찾기"를 누르면 조건으로 돌아갑니다. 조건을 바꾼 뒤 "찾기"를 다시 누릅니다.
7. 찾은 조건은 주소에 담깁니다(예: `/?region=11&type=12&tone=editor`). 이 주소를 보내면 받은 사람도 같은 조건의 결과를 봅니다. 뒤로 가기와 새로 고침에서도 같은 결과가 나옵니다.

## 환경변수

배포 서비스의 환경변수에 아래 이름으로 등록합니다. 값은 저장소에 적지 않습니다.

| 이름 | 용도 |
|---|---|
| `TOUR_API_KEY` | 공공데이터포털에서 발급한 TourAPI 인증키 |
| `ANTHROPIC_API_KEY` | Codyssey에서 받은 Anthropic 방식 API 키 (Claude 호출용) |
| `KAKAO_REST_API_KEY` | 카카오 디벨로퍼스 앱의 REST API 키 (가까운 지하철역 찾기) |

이 저장소의 배포에서는 Cloudflare Workers의 Variables and Secrets에 세 값을 Secret으로 등록했습니다. 서버 코드는 `os.getenv("이름")` 으로 읽습니다.

## LLM 모델

- 모델: `claude-haiku-4`
- 호출: Anthropic 공식 Python 라이브러리(`anthropic`)로, Codyssey가 제공하는 Anthropic 방식 API 주소에 요청합니다. (`core/reasons.py`)
- 프롬프트: `prompts/reason.txt`. 서버가 이 파일을 읽어 고른 말투와 장소 목록(가까운 지하철역 포함)을 넣고, 장소 목록 전체를 한 번의 호출로 보냅니다.
- LLM 답이 JSON 규칙에 어긋나면 장소별로 다시 골라 읽고, 그래도 읽지 못하면 장소 목록만 보여 줍니다.
- 가나나 한자가 섞인 문장은 쓰지 않습니다. 그 장소는 추천 이유 없이 보여 줍니다.

## 배포

| 부분 | 배포 서비스 | 다시 배포되는 때 |
|---|---|---|
| 화면 (`frontend/`) | GitHub Pages | `main`에 `frontend/` 변경이 올라올 때. GitHub Actions(`.github/workflows/pages.yml`)가 배포합니다 |
| 서버 (`app.py`, `core/`, `prompts/`) | Cloudflare Workers | `main`에 변경이 올라올 때. 저장소에 연결한 Cloudflare Workers Builds가 배포합니다 (설정은 `cloudflare/`) |

화면과 서버는 `https://2nd1-1.uxdbea.com` 한 주소에서 동작합니다. 이 주소로 온 요청 가운데 `/api/` 로 시작하는 것만 Cloudflare Workers의 서버로 가고, 나머지는 GitHub Pages의 화면으로 갑니다.

브라우저는 스크립트와 스타일 파일을 한 번 받으면 4시간 동안 다시 받지 않습니다(Cloudflare의 브라우저 캐시 설정). HTML은 10분마다 다시 받습니다. 그래서 화면을 배포할 때 `style.css`, `map.js`, `script.js`의 이름에 내용에서 뽑은 값을 넣습니다(예: `script.3bba7e79f6.js`). 내용이 바뀌면 이름이 바뀌어, 새 HTML이 옛 스크립트와 함께 쓰이지 않습니다. 저장소 안의 파일 이름은 그대로입니다.

미션이 권장한 Vercel 대신 이 구성을 쓴 이유는 다음과 같습니다. 화면은 GitHub Pages로 배포하기로 했는데, GitHub Pages는 정적 파일만 제공해 Python 서버를 실행할 수 없습니다. 그래서 서버를 따로 두되 같은 주소에서 동작하도록, 도메인(uxdbea.com)을 관리하는 Cloudflare의 Workers에 서버를 올리고 `/api/*` 경로만 연결했습니다.

## 내 컴퓨터에서 실행

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # .env 를 열어 키 세 개를 채웁니다
uvicorn app:app --reload
```

http://localhost:8000 에서 화면이, http://localhost:8000/api/ping 에서 `{"status":"ok"}` 가 나오면 정상입니다. 내 컴퓨터에서는 `app.py` 가 화면과 `/api/` 를 함께 제공합니다.

테스트는 `pip install pytest` 후 `python -m pytest` 로 실행합니다. 외부 API를 부르지 않아 키가 없어도 됩니다.

지도 그림(`frontend/map.js`)은 저장소에 들어 있어 다시 만들 필요가 없습니다. 경계 자료가 바뀌어 다시 만들 때는 [vuski/admdongkor](https://github.com/vuski/admdongkor)에서 행정동 경계 GeoJSON을 받아 `python tools/build_map.py <받은 파일>` 을 실행합니다. 도형을 합치고 줄이는 데 Node.js 도구인 mapshaper를 `npx` 로 불러 씁니다.

## 구조

| 위치 | 역할 |
|---|---|
| `frontend/` | 화면. 같은 주소의 `/api/` 경로만 호출 |
| `frontend/map.js` | 지역을 고르는 지도의 시도 경계 그림(SVG 경로). `tools/build_map.py` 가 만든 파일 |
| `frontend/og.png`, `frontend/favicon.*`, `frontend/apple-touch-icon.png` | 주소를 보냈을 때 보이는 그림과 아이콘 |
| `app.py` | 서버 시작 파일과 `/api/` 경로 |
| `core/places.py` | TourAPI 호출 (장소 목록) |
| `core/reasons.py` | Claude 호출과 말투 정의 (추천 이유) |
| `core/nearby.py` | 카카오 로컬 API 호출 (가까운 지하철역) |
| `core/http.py` | 외부 API 요청 공통 함수 |
| `prompts/reason.txt` | 추천 이유 프롬프트 |
| `cloudflare/` | Cloudflare Workers 배포 설정 |
| `.github/workflows/pages.yml` | GitHub Pages 배포 설정. 스크립트와 스타일 파일 이름에 내용에서 뽑은 값을 넣는 단계가 있음 |
| `tests/` | 자동 테스트 |
| `tools/build_map.py` | 행정동 경계 자료로 `frontend/map.js` 를 만드는 스크립트. 서비스가 동작할 때는 쓰지 않음 |
| [기획서.md](기획서.md) | 서비스 기획 |
| [제작검증기록.md](제작검증기록.md) | 제작 과정과 확인 기록 |

| API 경로 | 응답 |
|---|---|
| `/api/ping` | 서버 상태 `{"status":"ok"}` |
| `/api/options` | 지역, 장소 종류, 말투 목록. 시도 목록 호출이 실패하면 서버가 받아 둔 목록과 그 사실을 알리는 `notice` 를 줍니다 |
| `/api/recommend?region=&type=&tone=` | 장소 목록 `items` (이름, 주소, 사진, 추천 이유, 가까운 지하철역, 카카오맵 주소). 추천 이유를 받지 못하면 `notice`, 장소를 받지 못하면 `error` 가 함께 옵니다 |

## 설계 문서

- [기획서.md](기획서.md)
- 화면설계서 (Figma): https://www.figma.com/design/m9po9q33Eda4gkxMwgiSnr
- IA와 운영정책 (구글 시트): https://docs.google.com/spreadsheets/d/13biPh_XRcIbumgPbfxx39mnB4f_Yf1l1BUQEBy2BXoA/edit

## 데이터 출처

- 장소 정보와 사진: [한국관광공사 국문 관광정보 서비스](https://www.data.go.kr/data/15101578/openapi.do) (TourAPI)
- 가까운 지하철역: 카카오 로컬 API
- 지도의 시도 경계: 본 데이터는 통계청 통계지리정보서비스(SGIS, https://sgis.kostat.go.kr)에서 공공누리 제1유형으로 개방한 행정동 경계를 가공한 것이며(가공: vuski/admdongkor, https://github.com/vuski/admdongkor), CC BY 4.0으로 배포됩니다. 이 저장소는 그 자료(ver20261001)를 시도 단위로 합치고 작은 섬을 빼고 선을 단순하게 줄여 `frontend/map.js` 로 만들었습니다. 링크 미리보기 그림(`frontend/og.png`)의 지도도 같은 그림입니다.
