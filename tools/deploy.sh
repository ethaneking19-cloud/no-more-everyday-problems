#!/usr/bin/env bash
# Deploy the built site to Cloudflare Workers.
#
# This file owns the list of what actually ships: the pages build.py writes, the
# static assets they reference, and the Worker in front of them. CI and a local
# deploy both run it, so the list cannot drift.
#
# Local:  bash tools/deploy.sh   (uses your `wrangler login` session)
# CI:     set CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID in the environment
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

mkdir -p "$STAGE/site"
cd "$ROOT"

# Rebuild first, so a deploy always matches content/ instead of whatever HTML
# happens to be on disk. build.py is stdlib-only and deterministic.
PY=""
for candidate in python3 python; do
  if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c "import sys" >/dev/null 2>&1; then
    PY="$candidate"
    break
  fi
done
if [ -z "$PY" ]; then
  echo "deploy: python not found, cannot rebuild the site" >&2
  exit 1
fi
"$PY" build.py

cp ./*.html styles.css app.js affiliate.js robots.txt sitemap.xml "$STAGE/site/"
cp -r fonts images "$STAGE/site/"
# build.py writes the IndexNow key file that Bing and Yandex fetch by name.
cp ./*.txt "$STAGE/site/"
cp worker.js "$STAGE/"

cat > "$STAGE/wrangler.jsonc" <<'EOF'
{
  "name": "no-more-everyday-problems",
  "main": "./worker.js",
  "compatibility_date": "2026-12-01",
  "assets": {
    "directory": "./site",
    "binding": "ASSETS",
    "run_worker_first": true,
    "html_handling": "auto-trailing-slash"
  }
}
EOF

cd "$STAGE"
npx --yes wrangler@4 deploy
