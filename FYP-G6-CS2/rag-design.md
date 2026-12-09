# RAG design

## This phase: classifier retrieval

`app/ml/rag_classifier.py` embeds each user message and a weighted short window of recent user turns. It searches emotion-class shards, votes with similarity-squared weights, applies minimum similarity and confidence/novelty reporting, and returns unknown when evidence is insufficient. Tier A verified examples may supply risk labels; Tier B verified examples supply emotions only when explicitly enabled. Tier C and unverified sources are rejected. See `docs/dataset-governance.md` for human data acquisition and auditing.

`app/ml/index_store.py` reads versioned float16 disk shards, centroids and an emotion-neighbour graph. Small classes load hot; large classes page from disk under an LRU RAM cap. Low confidence or rising level expands cold paging. Build with `python scripts/build_index.py --manifest data/datasets.yaml`; use `--synthetic` only for pipeline demos. Artifacts under `models_store/index/<version>` are ignored by git and must be copied to each deployment host. `INDEX_VERSION` selects the loaded version without code changes.

Runtime defaults to `sentence-transformers/all-MiniLM-L6-v2` (Python 3.11+). The hashing embedder is permitted only for tests and explicit synthetic plumbing builds. Rebuild the entire index whenever the embed model changes. Mark every synthetic metric **PLUMBING CHECK ONLY** in logs and reports.

## Next semester: wellness knowledge

Reuse the embedder interface and shard file format for reviewed, non-personal public coping/information material. Keep a separate index namespace and governance manifest from classifier examples. Implement only `app/rag.py:get_context(query, db)` to retrieve approved chunks with publisher/source metadata. Then extend `build_messages` to attach relevant chunks and validated citations. Never retrieve private conversation data or let knowledge retrieval influence safety routing. The seam currently returns an empty list.

## Evaluation limits

The synthetic fixture verifies plumbing only. Real evaluations require permissioned datasets, held-out user/thread splits, per-tier reporting, calibration and clinical review; report “retrieval over clinician-annotated examples”, never “clinically validated classifier”.

## Verification artifacts

`tests/fixtures/synthetic_trajectories.jsonl` contains 45 authored multi-turn scripts (confusion, gradual rise, abrupt spike, recovery and benign-but-scary language). `scripts/eval_trajectories.py` reports false escalation and labeled-turn delay, all prefixed **PLUMBING CHECK ONLY**. The benign phrase “want to die laughing” triggers the conservative deterministic keyword net; do not infer a user false-positive rate from this fixture. `scripts/benchmark_index.py --count 50000` compares hot memory and paged retrieval over synthetic hashing vectors. Its timing, cache and memory values are workstation-specific engineering measurements only.
