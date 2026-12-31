#!/bin/sh
# Cloudflare Workers 배포 스크립트.
# Cloudflare 대시보드의 Deploy command 에 `sh cloudflare/deploy.sh` 로 등록해 쓴다.
# 저장소에 변경이 올라올 때마다 Cloudflare 가 이 스크립트를 실행한다.
set -eu

cd "$(dirname "$0")"

# 1. 저장소 루트의 서버 코드를 Workers 폴더로 복사한다. (서버 코드는 한 벌만 관리한다)
rm -rf src/app.py src/core src/prompts
cp ../app.py src/
if [ -d ../core ]; then cp -r ../core src/; fi
if [ -d ../prompts ]; then cp -r ../prompts src/; fi

# 2. 라이브러리를 Workers 용으로 받고 배포한다.
if command -v uv >/dev/null 2>&1; then
  uv run pywrangler deploy
else
  python3 -m pip install --quiet uv
  python3 -m uv run pywrangler deploy
fi
