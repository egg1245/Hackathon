#!/bin/sh
set -e

PATH="/usr/local/bin:$PATH"
export PATH

run_py() {
    docker compose run --rm dev sh -c "uv run ruff check . && uv run mypy --cache-dir /tmp/hackathon-mypy core algorithms api benchmarks/v2 && uv run pytest -q"
}

run_fe() {
    docker compose run --rm dev sh -c "cd frontend && pnpm install --frozen-lockfile && pnpm test && pnpm build"
}

case "${1:-}" in
    py)
        run_py
        ;;
    fe)
        run_fe
        ;;
    all)
        run_py
        run_fe
        ;;
    *)
        echo "Usage: $0 {py|fe|all}" >&2
        exit 1
        ;;
esac
