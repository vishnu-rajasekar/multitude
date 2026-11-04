#!/usr/bin/env bash
# One command that verifies the whole project. Agents run this before saying "done".
#   scripts/check.sh          everything
#   scripts/check.sh --fast   skip the web build and evals
#   scripts/check.sh --ui     everything, plus drive the built app in headless Chrome
set -euo pipefail
cd "$(dirname "$0")/.."
step() { printf '\n== %s\n' "$1"; }

step "lint (ruff)"
uv run ruff check backend scripts evals

echo
echo "== versions: changed study code has a new version"
uv run python scripts/check_versions.py

step "tests (pytest)"
uv run pytest -q

step "saved projects rebuild exactly as recorded (local record; skipped if none)"
uv run python scripts/saved_projects.py --check

step "contract: schema.json matches backend/multitude/contracts.py"
uv run python scripts/export_schema.py --check

step "contract: types.ts matches schema.json"
(cd web && pnpm -s gen:types >/dev/null)
git diff --quiet -- web/src/contract/types.ts || {
  echo "web/src/contract/types.ts changed after regeneration. Commit the regenerated file."; exit 1; }

if [[ "${1:-}" != "--fast" ]]; then
  step "web: typecheck and build"
  (cd web && pnpm -s build >/dev/null && echo "web build ok")

  if [[ -f evals/run_evals.py ]]; then
    step "evals"
    uv run python evals/run_evals.py
  fi
fi
if [[ "${1:-}" == "--ui" ]]; then
  step "ui: drive the app in headless Chrome (map visible, reload restores, no console errors)"
  PORT=8765
  uv run uvicorn multitude.api:app --port "$PORT" >/dev/null 2>&1 &
  SERVER=$!
  trap 'kill "$SERVER" 2>/dev/null' EXIT
  for _ in $(seq 1 60); do curl -s -m 1 "localhost:$PORT/api/health" >/dev/null && break; sleep 0.5; done
  out=$(mktemp -d)
  uv run python scripts/screenshot.py "http://127.0.0.1:$PORT/" "$out" | tee "$out/log.txt"
  grep -q "console errors: none" "$out/log.txt" || { echo "UI check found console errors"; exit 1; }
fi
printf '\nALL CHECKS PASSED\n'
