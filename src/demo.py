
"""demo.py - runs synthetic experiments and produces charts using the indexer module"""
import os, time, json
from pathlib import Path
import matplotlib.pyplot as plt

from indexer import generate_synthetic_chain, OnchainIndexer, BloomFilter

HERE = Path(__file__).parent
CHARTS = HERE.parent / "charts"
OUT = HERE.parent / "outputs"
for p in (CHARTS, OUT):
    p.mkdir(parents=True, exist_ok=True)

def run_query_time_experiment(block_sizes=[200, 500, 1000, 2000], avg_txs=15, unique_addresses=5000, shard_size=100):
    naive_times = []
    indexed_times = []
    build_times = []
    hits_counts = []
    for nb in block_sizes:
        print(f"Generating chain with {nb} blocks...")
        chain = generate_synthetic_chain(num_blocks=nb, avg_txs_per_block=avg_txs, unique_addresses=unique_addresses, seed=nb)
        test_addr = chain[0]["transactions"][0]["from"]
        t0 = time.perf_counter()
        naive_res = OnchainIndexer.naive_scan(chain, test_addr)
        t1 = time.perf_counter()
        naive_times.append(t1-t0)
        dbpath = OUT / f"index_{nb}.db"
        if dbpath.exists():
            dbpath.unlink()
        idx = OnchainIndexer(db_path=str(dbpath), shard_size=shard_size, bloom_m=8192, bloom_k=6)
        t0 = time.perf_counter()
        idx.build_index(chain)
        t1 = time.perf_counter()
        build_times.append(t1-t0)
        t0 = time.perf_counter()
        idx_res = idx.query_address(test_addr)
        t1 = time.perf_counter()
        indexed_times.append(t1-t0)
        hits_counts.append(len(idx_res))
        print(f"Blocks={nb}: naive={naive_times[-1]:.4f}s, build={build_times[-1]:.4f}s, indexed={indexed_times[-1]:.6f}s, hits={hits_counts[-1]}")
    plt.figure()
    plt.plot(block_sizes, naive_times, marker='o', label='Naive full-scan')
    plt.plot(block_sizes, indexed_times, marker='o', label='Indexed query')
    plt.xlabel("Number of blocks (synthetic)")
    plt.ylabel("Query time (s)")
    plt.title("Query time: naive vs indexed")
    plt.legend()
    plt.tight_layout()
    plt.savefig(CHARTS / "query_time_comparison.png")
    plt.close()
    return {"block_sizes": block_sizes, "naive_times": naive_times, "indexed_times": indexed_times, "build_times": build_times, "hits": hits_counts}

def run_bloom_fp_experiment(n=5000, test_queries=2000, k=6, m_bits_list=[4096, 8192, 16384, 32768, 65536]):
    import hashlib
    addresses = [f"0x{hashlib.sha1(str(i).encode()).hexdigest()[:40]}" for i in range(n)]
    fp_rates = []
    bits_per_element = []
    for m in m_bits_list:
        bf = BloomFilter(m_bits=m, k=k)
        for a in addresses:
            bf.add(a)
        false_pos = 0
        for q in range(test_queries):
            key = f"0x{hashlib.sha1(('test-'+str(q)+'-'+str(m)).encode()).hexdigest()[:40]}"
            if key in bf:
                false_pos += 1
        fp = false_pos / test_queries
        fp_rates.append(fp)
        bits_per_element.append(m / n)
        print(f"m={m}, bits/elem={m/n:.2f}, fp_rate={fp:.4f}")
    plt.figure()
    plt.plot(bits_per_element, fp_rates, marker='o')
    plt.xlabel("Bits per element (m / n)")
    plt.ylabel("Empirical false-positive rate")
    plt.title("Bloom filter: FP rate vs bits per element")
    plt.tight_layout()
    plt.savefig(CHARTS / "bloom_fp_vs_bits_per_element.png")
    plt.close()
    return {"m_bits": m_bits_list, "bits_per_element": bits_per_element, "fp_rates": fp_rates}

def draw_workflow():
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    fig, ax = plt.subplots(figsize=(8,4))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 4)
    ax.axis('off')
    boxes = [
        (0.5, 2.2, "Block stream\n(append-only ledger)"),
        (3.5, 2.2, "Shard & Bloom\n(per shard)"),
        (6.5, 2.2, "Postings DB\n(per shard postings)"),
        (4.5, 0.5, "Query Planner\n(check blooms -> fetch postings)")
    ]
    for x, y, label in boxes:
        r = Rectangle((x, y), 2, 1.0, fill=False)
        ax.add_patch(r)
        ax.text(x+1, y+0.5, label, va='center', ha='center')
    ax.annotate("", xy=(3.5, 2.7), xytext=(2.5, 2.7), arrowprops=dict(arrowstyle="->"))
    ax.annotate("", xy=(6.5, 2.7), xytext=(5.5, 2.7), arrowprops=dict(arrowstyle="->"))
    ax.annotate("", xy=(5, 1.5), xytext=(5, 1.05), arrowprops=dict(arrowstyle="->"))
    ax.annotate("", xy=(5, 2.2), xytext=(7.5, 1.5), arrowprops=dict(arrowstyle="->"))
    ax.set_title("High-level workflow: sharded index + per-shard Bloom filters")
    plt.tight_layout()
    plt.savefig(CHARTS / "workflow.png")
    plt.close()

if __name__ == "__main__":
    print("Running demo experiments...")
    res1 = run_query_time_experiment(block_sizes=[200, 500, 1000, 2000], avg_txs=15, unique_addresses=5000, shard_size=100)
    res2 = run_bloom_fp_experiment(n=5000, test_queries=2000, k=6, m_bits_list=[4096, 8192, 16384, 32768, 65536])
    draw_workflow()
    summary = {"query_time_experiment": res1, "bloom_fp_experiment": res2}
    with open(OUT / "summary.json", "w") as f:
        json.dump(summary, f, indent=2)
    print("Demo complete. Charts saved to charts/ and outputs/")
