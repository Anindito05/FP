"""Synthetic 50k-vector retrieval benchmark; all reported numbers are plumbing only."""
import argparse, statistics, sys, tempfile, time, tracemalloc
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.ml.embedder import HashingEmbedder
from app.ml.index_store import IndexStore,build_index,_dot

def main():
    ap=argparse.ArgumentParser();ap.add_argument("--count",type=int,default=50000);args=ap.parse_args()
    emotions=("joy","sadness","fear","anger","confusion","neutral")
    phrases=("calm sunny day","worried about the future","confused by this task","frustrated at work","feeling low today","glad to see a friend","anxious before exams","overwhelmed and tired")
    rows=[{"dataset_id":"synthetic_benchmark","item_id":str(i),"emotion":emotions[i%len(emotions)],"level":i%5,"intent":"vent","tier":"synthetic","text":phrases[i%len(phrases)]} for i in range(args.count)]
    with tempfile.TemporaryDirectory(prefix="rag-bench-") as tmp:
        root=Path(tmp);build_index(rows,HashingEmbedder(),root,"benchmark",hot_per_class=16)
        query=HashingEmbedder().encode(["worried and overwhelmed today"])[0]
        candidates=[]
        for label,force_cold in (("hot",False),("paged",True)):
            tracemalloc.start();store=IndexStore(root,ram_budget_mb=32,page_size=256);store.load()
            if not candidates:candidates=sorted(store.centroids,key=lambda key:_dot(store.centroids[key],query),reverse=True)[:2]
            if not force_cold:
                # Benchmark configuration with all shard vectors warmed in RAM.
                for key,info in store.manifest["shards"].items():
                    from app.ml.index_store import _load_vectors
                    store.hot[key]=_load_vectors(root/info["vectors"])
            lat=[]
            for _ in range(3):
                started=time.perf_counter();store.search(query,top_k=8,min_similarity=-1,candidate_classes=candidates,cold=force_cold);lat.append((time.perf_counter()-started)*1000)
            _,peak=tracemalloc.get_traced_memory();tracemalloc.stop();stats=store.stats()
            print(f"PLUMBING CHECK ONLY: {label}: p50_ms={statistics.median(lat):.2f} p95_ms={sorted(lat)[int(.95*(len(lat)-1))]:.2f} python_heap_peak_mb={peak/1048576:.2f} index_vectors_and_cache_mb={stats['ram_used_mb']:.2f} cache_hit_rate={stats['cache_hit_rate']:.3f} pages_loaded={stats['pages_loaded']} pages_per_query={stats['pages_loaded_per_query']:.2f}",flush=True)
            store.close()
    print(f"PLUMBING CHECK ONLY: vectors={args.count}; synthetic hashing vectors and hand-authored phrase templates; not a production workload.")
if __name__=="__main__":main()
