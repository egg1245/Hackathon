# Agent Rules

- **NEVER install or run `python`, `pip`, `uv`, `node`, or `npm` directly on the host machine.** ALWAYS execute them inside the Docker dev container via `docker compose run --rm dev ...` or `./check.sh`.
- **Single Source of Truth:** Always treat `SPEC.md` as the single source of truth once it exists.
- **Protected Contracts:** NEVER modify `core/schemas.py` or `algorithms/base.py` without explicit permission in the current prompt.
- **Test Integrity:** NEVER weaken or delete existing tests to make checks pass; fix the implementation instead.
- **Determinism:** Every algorithm MUST accept `seed: int` and be deterministic.
- **Modularity & Typing:** Keep files modular (<250 lines) and strictly typed.
- **Mandatory Verification Gate:**
  - Never report a Python task done until `./check.sh py` exits 0.
  - Never report a Frontend task done until `./check.sh fe` exits 0.
