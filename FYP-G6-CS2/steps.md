# Phase 3 build steps

1. Read architecture/design/auth/rag docs and inspect existing APIs.
2. Keep the deterministic keyword scan first-class; add level taxonomy and governance-gated local classifier retrieval.
3. Build versioned local shards only from verified manifest entries or explicit synthetic fixture mode.
4. Persist mood labels/scores only and route level 4 to the scripted crisis handler before any companion call.
5. Use Alex prompt plus honesty guard for normal replies; keep V2 analysis prompt exclusively as an offline baseline.
6. Update admin and client contracts, then run backend/fake tests and frontend build/lint.
7. Add governed datasets only after human verification; synthetic metrics are never effectiveness claims.

## Current implementation notes

`python scripts/build_index.py --synthetic --version demo` builds the example index. Normal startup without a built index is degraded but functional. The Python 3.11+ deployment setup is documented in `steps.md`; the checked-in dev virtual environment may not match it.

## Verification follow-up (2026-11-28)

`scripts/make_synthetic_trajectories.py` creates 45 labelled synthetic multi-turn scripts. Run `python scripts/eval_trajectories.py` for a **PLUMBING CHECK ONLY** of hand-supplied labels and trajectory logic. Run `python scripts/benchmark_index.py --count 50000` for a **PLUMBING CHECK ONLY** hot-memory versus cold-page retrieval comparison. Neither script provides real-user or clinical evidence. `scripts/smoke_e2e.py` exercises the service workflow with fake persistence and a fake companion client.

The current verification host cannot complete the requested clean Python 3.11 run: only Python 3.10.8 and 3.14.0 are installed, package downloads fail because DNS/network access to PyPI is unavailable, and `asyncio.run` hangs while Windows creates its internal socketpair in this sandbox. The 3.11 full-suite, API smoke and Neon migration sequence must be rerun from a normal development host. Neon credentials exist in the ignored `.env`, but the attempted `upgrade head`, `downgrade -1`, `upgrade head` connections each timed out. Docker Desktop's daemon is also unavailable here.
