#!/usr/bin/env bash
# One command that verifies the whole project. Agents run this before saying "done".
#   scripts/check.sh          everything
#   scripts/check.sh --fast   skip the web build and evals
set -euo pipefail
cd "$(dirname "$0")/.."
step() { printf '\n== %s\n' "$1"; }

step "lint (ruff)"
uv run ruff check backend scripts evals

step "tests (pytest)"
uv run pytest -q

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
printf '\nALL CHECKS PASSED\n'
