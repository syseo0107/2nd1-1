#!/bin/sh
# 배포 직전에 Wrangler 가 실행하는 준비 스크립트. (wrangler.jsonc 의 build.command)
# 저장소에 변경이 올라올 때마다 Cloudflare 가 `npx wrangler deploy` 를 실행하고, 그때 이 스크립트가 먼저 돈다.
set -eu

cd "$(dirname "$0")"

# 1. 저장소 루트의 서버 코드를 Workers 폴더로 복사한다. (서버 코드는 한 벌만 관리한다)
rm -rf src/app.py src/core src/prompts
cp ../app.py src/
if [ -d ../core ]; then cp -r ../core src/; fi
if [ -d ../prompts ]; then cp -r ../prompts src/; fi

# 2. pyproject.toml 에 적은 라이브러리를 Workers 용으로 받아 python_modules 폴더에 둔다.
if [ "${SKIP_PYTHON_PACKAGES:-}" = "1" ]; then
  echo "라이브러리 받기를 건너뜁니다."
elif command -v uv >/dev/null 2>&1; then
  uv run pywrangler sync
else
  python3 -m pip install --quiet uv
  python3 -m uv run pywrangler sync
fi
