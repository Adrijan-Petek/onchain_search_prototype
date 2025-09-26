# On-Chain Fast Search Prototype

This package contains a compact, runnable prototype of a **fast on-chain search** system using a **sharded inverted index** and **per-shard Bloom filters**. It is intended as an educational, practical starting point that you can run locally and extend.

## Contents (in the ZIP)
- `src/indexer.py` — Core implementation (BloomFilter, OnchainIndexer, chain generator).
- `src/demo.py` — Runs synthetic experiments, builds the index, and produces charts.
- `charts/` — Generated visualizations (after running `demo.py`):  
  - `query_time_comparison.png`  
  - `bloom_fp_vs_bits_per_element.png`  
  - `workflow.png`
- `outputs/` — Example index DB files and summary after running demo.
- `run_demo.sh` — Convenience script to run the demo.
- `requirements.txt` — Required Python packages (matplotlib).
- `README.md` — This file.

---

## Quick start (step-by-step)

1. **Unzip** the package and `cd` into the folder (if you downloaded the ZIP):
   ```bash
   unzip onchain_search_prototype.zip -d onchain_search_package
   cd onchain_search_package
   ```

2. **Install dependencies** (recommended inside a virtualenv):
   ```bash
   python3 -m venv venv && source venv/bin/activate
   pip install -r requirements.txt
   ```

3. **Run the demo**:
   ```bash
   ./run_demo.sh
   ```
   This will generate synthetic chains, build indexes for several sizes, and produce charts in the `charts/` directory and index DB files in `outputs/`.

4. **Inspect** the generated charts:
   - `charts/query_time_comparison.png` — compares a naive full-chain scan to the indexed query across different chain sizes.
   - `charts/bloom_fp_vs_bits_per_element.png` — empirical Bloom false-positive rate vs bits-per-element.
   - `charts/workflow.png` — visual workflow diagram of the system.

5. **Use the indexer in your own scripts**:
   See `src/indexer.py` for `OnchainIndexer.build_index(chain)` and `OnchainIndexer.query_address(address)` usage.

---

## Design notes & how it works (short)

- **Why sharding?** Divide blocks into fixed-size shards (e.g., 100-block ranges) so each shard stores a small postings set and a small Bloom filter. Queries only touch shards whose Bloom filters say "maybe".
- **Bloom filters** are tiny, probabilistic structures used to quickly rule out shards that don't contain the target key (address/topic/selector). Bloom filters may yield false positives (a small fraction) but never false negatives.
- **Postings lists**: per-shard exact lists mapping a key to a list of transaction references (`{hash, block}`). These are fetched only when Bloom returns "maybe".
- **Query flow**: Check per-shard Bloom filters → fetch postings from candidate shards → combine/return results. This reduces disk reads dramatically for common queries and scales well horizontally.

---

## Production hardening ideas (next steps)
- Replace SQLite with RocksDB/LevelDB for large-scale storage and performance.
- Compress postings (delta encoding + varints) and store binary blobs.
- Persist Bloom filters in memory or a fast cache (Redis, memory-mapped files).
- Add a coordinator for distributed shards and a query planner for boolean queries (AND/OR by intersection of postings).
- Add incremental indexing pipeline to keep the index up-to-date with new blocks.

---

## License
MIT — feel free to use and adapt.
