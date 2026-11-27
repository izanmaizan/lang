"""Satu perintah cek: backend pytest + frontend build + frontend test."""
#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

echo "== backend: pytest =="
if docker compose ps --status running --services 2>/dev/null | grep -qx lang; then
  docker compose exec -T lang python -m pytest -q app/tests
else
  python3 -m pytest -q app/tests
fi

echo "== frontend: build =="
(cd frontend && npm run build)

echo "== frontend: test =="
(cd frontend && npx ng test --watch=false)

echo "OK"
