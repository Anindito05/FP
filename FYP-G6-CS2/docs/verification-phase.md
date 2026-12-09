# Verification phase report (2026-11-28)

## Completed checks

- Runtime `EMBED_MODEL` default is `sentence-transformers/all-MiniLM-L6-v2`. The hashing embedder now requires an explicit test/demo opt-in. `scripts/build_index.py --synthetic` explicitly chooses hashing only for the synthetic fixture.
- Rebuilt the synthetic index with `python scripts/build_index.py --synthetic --version verify` (7 fixture rows).
- `python scripts/run_eval.py` completed. All reported fixture metrics are **PLUMBING CHECK ONLY**: the tiny fixture scores 1.000 macro-F1 and 1.000 RAG F2; this is training-fixture reuse and says nothing about generalization. The prompt-only row is a placeholder (all-negative predictions), not a measured V2 prompt baseline.
- Created 45 labelled synthetic multi-turn scripts in `tests/fixtures/synthetic_trajectories.jsonl`. The trajectory run reported **PLUMBING CHECK ONLY**: 0.40 false-escalation rate per benign scenario turn and 0.50 per benign scenario script; 27/27 escalation scripts detected at the supplied label turn (mean 0-turn delay); 27 abrupt flags. The conservative keyword net flags “want to die laughing”; this fixture is not representative of real-user false-positive rates. Inputs to the trajectory tracker are hand-supplied synthetic instant labels, not RAG predictions.
- `python -m pytest -q tests/test_phase3_classifier.py tests/test_risk.py`: 9 passed.
- Python 3.10 `py_compile` succeeded for the changed scripts and `tests/test_chat_flow.py`.
- Final 50k-vector benchmark (`python scripts/benchmark_index.py --count 50000`, top two centroid candidates, three scans each) completed and cleaned up: hot control p50/p95 9,589.06 ms, Python heap peak 849.57 MiB, logical vectors/cache 36.62 MiB; paged p50/p95 3,797.98 ms, Python heap peak 226.10 MiB, logical vectors/cache 24.41 MiB, cache hit rate 0.667, 22 pages/query. Search now keeps only top-k neighbours in a heap rather than allocating one result per match, and `IndexStore.close()` releases shard handles. **PLUMBING CHECK ONLY**: values reflect this Windows machine, its Python-list representation, synthetic vectors and a two-class candidate set; heap peaks include per-object Python overhead and are not the same as logical vector/cache bytes. No production performance claim is made.

## Blocked checks

- Python 3.11 is not installed. Available interpreters were Python 3.10.8 and 3.14.0. `py -0p` reports no registered Python installations. The clean `.venv-verify` environment was created with 3.14 but remains without installed packages.
- PyPI access failed at DNS resolution, so sentence-transformers and faiss-cpu could not be installed here. The existing Python 3.10 venv has argon2-cffi but does not have either package.
- Full `pytest -q` was attempted but the Windows Proactor event loop blocked in `socket.socketpair()` before async tests could run. A minimal `asyncio.run(asyncio.sleep(0))` reproduces the same hang; this is a host/sandbox issue, not a test assertion. Several phase-2 analysis tests were updated to assert that runtime analysis does not call the offline V2 prompt baseline.
- `scripts/smoke_e2e.py` is available as a service workflow harness with fake persistence and fake LLM. It hits the same event-loop socketpair hang before workflow execution.
- `DATABASE_URL_DIRECT` is present in the ignored `.env`; its value is not recorded here. All three requested Alembic operations (upgrade head, downgrade -1, upgrade head) timed out connecting. Docker CLI exists, but Docker Desktop's Linux engine pipe is missing, so local Postgres cannot start on this host.

## Rerun on a normal development host

Install Python 3.11 and network/package access, create a clean venv and run `pip install -r requirements.txt`; then run `pytest -q`, `python scripts/smoke_e2e.py`, `python scripts/build_index.py --synthetic --version verify`, `python scripts/run_eval.py`, `python scripts/eval_trajectories.py`, and `python scripts/benchmark_index.py --count 50000`. With Neon dev credentials, run the migration sequence from the project root. Do not report synthetic outputs as effectiveness or clinical validation.
