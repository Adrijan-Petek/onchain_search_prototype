
"""onchain_indexer - simple sharded inverted index + per-shard Bloom filters
Compact, educational prototype.
"""

import sqlite3, json, hashlib, struct, os
from collections import defaultdict
from typing import List

class BloomFilter:
    def __init__(self, m_bits=8192, k=6):
        self.m = m_bits
        self.k = k
        self.bitarr = 0  # use Python int as a compact bit array

    def _hashes(self, key: bytes):
        # Use multiple hash seeds derived from sha256
        h = hashlib.sha256(key).digest()
        for i in range(self.k):
            start = (i*8) % (len(h)-7)
            val = struct.unpack_from(">Q", h, start)[0]
            yield val % self.m

    def add(self, key: str):
        for pos in self._hashes(key.encode('utf-8')):
            self.bitarr |= (1 << pos)

    def __contains__(self, key: str):
        for pos in self._hashes(key.encode('utf-8')):
            if not (self.bitarr >> pos) & 1:
                return False
        return True

    def to_bytes(self):
        num_bytes = (self.m + 7)//8
        return self.bitarr.to_bytes(num_bytes, 'big')

    @classmethod
    def from_bytes(cls, b: bytes, m_bits=8192, k=6):
        bf = cls(m_bits=m_bits, k=k)
        bf.bitarr = int.from_bytes(b, 'big')
        return bf


class OnchainIndexer:
    """ Builds a sharded inverted index stored in SQLite (educational) """

    def __init__(self, db_path="onchain_index.db", shard_size=100, bloom_m=8192, bloom_k=6):
        self.db_path = db_path
        self.shard_size = shard_size
        self.bloom_m = bloom_m
        self.bloom_k = bloom_k

    def build_index(self, chain: List[dict]):
        if os.path.exists(self.db_path):
            os.remove(self.db_path)
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        cur.execute("CREATE TABLE shards(shard_id INTEGER PRIMARY KEY, start_block INTEGER, end_block INTEGER, bloom BLOB)")
        cur.execute("CREATE TABLE postings(address TEXT, shard_id INTEGER, tx_list BLOB, PRIMARY KEY(address, shard_id))")
        conn.commit()

        shard_postings = defaultdict(lambda: defaultdict(list))
        shard_blooms = {}

        for blk in chain:
            blknum = blk["block_number"]
            shard_id = blknum // self.shard_size
            if shard_id not in shard_blooms:
                shard_blooms[shard_id] = BloomFilter(m_bits=self.bloom_m, k=self.bloom_k)
            for tx in blk["transactions"]:
                txref = {"hash": tx["hash"], "block": tx["block"]}
                for addr in (tx["from"], tx["to"]):
                    shard_postings[shard_id][addr].append(txref)
                    shard_blooms[shard_id].add(addr)
                for topic in tx.get("topics", []):
                    tkey = f"topic:{topic}"
                    shard_postings[shard_id][tkey].append(txref)
                    shard_blooms[shard_id].add(tkey)

        # persist
        for shard_id, postings in shard_postings.items():
            start_block = shard_id * self.shard_size
            end_block = start_block + self.shard_size - 1
            bloom_bytes = shard_blooms[shard_id].to_bytes()
            cur.execute("INSERT INTO shards(shard_id, start_block, end_block, bloom) VALUES (?, ?, ?, ?)",
                        (shard_id, start_block, end_block, bloom_bytes))
            for addr, txs in postings.items():
                cur.execute("INSERT INTO postings(address, shard_id, tx_list) VALUES (?, ?, ?)",
                            (addr, shard_id, json.dumps(txs).encode('utf-8')))
        conn.commit()
        conn.close()

    def query_address(self, address: str) -> List[dict]:
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        cur.execute("SELECT shard_id, start_block, end_block, bloom FROM shards")
        candidates = []
        for shard_id, start_block, end_block, bloom_blob in cur.fetchall():
            bf = BloomFilter.from_bytes(bloom_blob, m_bits=self.bloom_m, k=self.bloom_k)
            if address in bf:
                candidates.append(shard_id)

        results = []
        if candidates:
            q = "SELECT tx_list FROM postings WHERE address = ? AND shard_id = ?"
            for sid in candidates:
                cur.execute(q, (address, sid))
                r = cur.fetchone()
                if r:
                    results.extend(json.loads(r[0].decode('utf-8')))
        conn.close()
        return results

    @staticmethod
    def naive_scan(chain: List[dict], address: str) -> List[dict]:
        res = []
        for blk in chain:
            for tx in blk["transactions"]:
                if tx["from"] == address or tx["to"] == address or address in tx.get("topics", []):
                    res.append({"hash": tx["hash"], "block": tx["block"]})
        return res


def generate_synthetic_chain(num_blocks=2000, avg_txs_per_block=10, unique_addresses=2000, seed=42):
    import random, hashlib
    random.seed(seed)
    chain = []
    addresses = [f"0x{hashlib.sha1(str(i).encode()).hexdigest()[:40]}" for i in range(unique_addresses)]
    tx_counter = 0
    for blk in range(num_blocks):
        txs = []
        num_txs = max(1, int(random.gauss(avg_txs_per_block, avg_txs_per_block*0.3)))
        for _ in range(num_txs):
            sender = random.choice(addresses)
            receiver = random.choice(addresses)
            tx_hash = hashlib.sha256(f"{blk}-{tx_counter}-{sender}-{receiver}".encode()).hexdigest()
            topics = [f"topic:{random.randint(0,100)}" for _ in range(random.randint(0,3))]
            txs.append({"hash": tx_hash, "from": sender, "to": receiver, "topics": topics, "block": blk})
            tx_counter += 1
        chain.append({"block_number": blk, "transactions": txs})
    return chain
