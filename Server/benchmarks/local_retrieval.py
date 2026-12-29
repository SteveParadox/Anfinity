"""Exercise real ranking and vector fallback code without Qdrant, a model or an API."""
import asyncio
import hashlib
import importlib.util
import json
import logging
import re
import sys
import time
from functools import lru_cache
from pathlib import Path

from check_search import ROOT, rag, top
from workspace_load import corpus, stats, batch

spec = importlib.util.spec_from_file_location("local_vectors", ROOT / "app/services/vector_db.py")
vectors = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vectors)
vectors.HAS_QDRANT = False  # Force the checked-in in-memory fallback, even on a developer machine.


class FeatureHash:
    """A deterministic token projection for plumbing checks, not semantic inference."""
    @staticmethod
    def get_dimension():
        return 128

    @staticmethod
    @lru_cache(maxsize=16384)
    def project(word):
        return hashlib.shake_256(word.encode()).digest(128)

    def embed_query(self, text):
        terms = set(re.findall(r"\w+", text.lower()))
        return [sum(column) - len(terms) * 127.5
                for column in zip(*(self.project(word) for word in sorted(terms)))]


async def main():
    logging.disable(logging.WARNING)
    encoder = FeatureHash()
    for size in (100, 1000, 10000):
        store = vectors.VectorDBClient(require_qdrant=False, embedding_dim=128)
        rag.get_vector_db_client.return_value = store
        rag.get_embedding_service.return_value = encoder
        docs, queries = corpus(size)
        points = [dict(id=d['file'], vector=encoder.embed_query(d['body']), payload=dict(
            workspace_id='local', chunk_id=d['file'], document_id=d['file'], text=d['body'],
            document_title=d['file'])) for d in docs]
        if not store.upsert_vectors('local', points):
            raise RuntimeError('Fallback insert failed')
        # A retried write must replace its point rather than growing the collection.
        if not store.upsert_vectors('local', points[:1]) or len(store.mock_storage['local']) != size:
            raise RuntimeError('Duplicate after retry')
        readers = (rag.RAGRetriever(), top.TopKRetriever(None, similarity_threshold=.45))

        async def read(i):
            q = queries[i]
            t = time.perf_counter()
            r = await asyncio.to_thread(readers[i % 2].retrieve, q['q'], 'local', top_k=10)
            ms = (time.perf_counter() - t) * 1000
            ids = [c.document_id for c in r.chunks]
            if len(ids) > 10 or len(ids) != len(set(ids)) or any(i not in expected for i in ids):
                raise RuntimeError('Bad result shape')
            return dict(ms=ms, policy=['rag','strict'][i % 2], hit=q['target'] in ids, empty=not ids)

        expected = {d['file'] for d in docs}
        await batch([98, 99], 1, read)
        for concurrency in (1, 5, 20):
            start = time.perf_counter()
            rows = await batch(range(40), concurrency, read)
            print(json.dumps(dict(mode='in-memory feature hash', size=size, concurrency=concurrency,
                seconds=time.perf_counter()-start, latency=stats([r['ms'] for r in rows]),
                hits=sum(r['hit'] for r in rows), empty=sum(r['empty'] for r in rows),
                rows=rows)), flush=True)


if __name__ == '__main__':
    asyncio.run(main())
