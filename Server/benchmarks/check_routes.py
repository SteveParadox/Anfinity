"""Exercise the actual FastAPI routers with in-process substitutes for infrastructure."""
import json
import logging
from datetime import datetime, timezone
import sys
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import httpx
from fastapi import FastAPI, HTTPException

from check_search import ROOT, module, rag, top

ws = uuid4()
user = SimpleNamespace(id=uuid4())
db = SimpleNamespace(scalar=AsyncMock(return_value=ws), execute=AsyncMock(return_value=MagicMock()))


async def current_user():
    return user


async def context():
    return SimpleNamespace(workspace_id=ws)


async def session():
    return db


module('app.api', __path__=[str(ROOT / 'app/api')])
module('app.core')
module('app.core.auth', get_current_active_user=current_user, get_current_user=current_user,
       WorkspaceContext=object, get_workspace_context=context)
module('app.core.permissions', ensure_workspace_permission=AsyncMock())
module('app.database')
module('app.database.models', Chunk=MagicMock(), Note=MagicMock(), SearchQuery=MagicMock(), Document=MagicMock(), DocumentStatus=MagicMock(), User=object,
       Workspace=MagicMock(), WorkspaceMember=MagicMock(), WorkspaceSection=MagicMock())
module('app.database.session', get_db=session, log_session_query_metrics=MagicMock())
module('app.services.billing', enforce_entitlement_limit=AsyncMock(), increment_usage_counter=AsyncMock())
service = SimpleNamespace(log_search_execution=AsyncMock(return_value='new-log'), search=AsyncMock())
module('app.services.postgresql_search', get_postgresql_search_service=MagicMock())
module('app.services.search_highlights', SearchHighlightExtractor=MagicMock(), SearchTextChunk=object,
       stable_content_fingerprint=MagicMock())
module('app.services.search_log_storage', insert_search_log=AsyncMock())
module('redis')
module('redis.asyncio', Redis=object)
module('sqlalchemy.ext')
module('sqlalchemy.ext.asyncio', AsyncSession=object)
sys.modules['sqlalchemy'].select = MagicMock()
sys.modules['sqlalchemy'].func = MagicMock()
sys.modules['sqlalchemy'].text = MagicMock()
sys.modules['app.config'].settings = SimpleNamespace(
    FRONTEND_URL='http://localhost', EMBEDDING_PROVIDER='test', EMBEDDING_BATCH_SIZE=1)
from app.api import retrieval, search
from app.services.semantic_search import SemanticSearchService, SemanticSearchResult
from local_retrieval import vectors

app = FastAPI()
app.include_router(retrieval.router)
app.include_router(search.router)


class Routes(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url='http://test')
        self.addAsyncCleanup(self.client.aclose)
        db.scalar.return_value = ws
        db.begin_nested = MagicMock()
        self.enterContext(patch.object(search, 'get_semantic_search_service', return_value=service))
        self.store = rag.get_vector_db_client.return_value = MagicMock()
        self.store.resolve_collection_name.return_value = str(ws)
        self.store.search_similar.return_value = [dict(similarity=.9, payload=dict(
            workspace_id=str(ws), chunk_id='c', document_id='d', text='Dispatch alert', document_title='Ops'))]
        self.calls = []
        embed = rag.get_embedding_service.return_value = MagicMock()
        embed.get_dimension.return_value = 3

        def encode(query):
            self.calls.append(threading.get_ident())
            return [1., 2., 3.]
        embed.embed_query.side_effect = encode

    async def test_invalid_workspace(self):
        for method, path in [('GET', '/retrieve/stats/invalid'), ('POST', '/retrieve/search/invalid?query=abc')]:
            response = await self.client.request(method, path)
            self.assertEqual(response.status_code, 400)
        self.assertFalse(self.calls)

    async def test_access_before_embedding(self):
        with patch.object(retrieval, 'ensure_workspace_permission', AsyncMock(side_effect=HTTPException(403))) as gate:
            for route, payload in [('top-k', {'query': 'dispatch'}), ('bulk-retrieve', {'queries': ['dispatch']})]:
                response = await self.client.post(f'/retrieve/{route}/{ws}', json=payload)
                self.assertEqual(response.status_code, 403)
                gate.assert_awaited_with(ws, user, db, section='search', action='create')
        self.assertFalse(self.calls)

    async def test_bulk_validation(self):
        for queries in [['  '], ['a' * 2001], ['same', 'same']]:
            response = await self.client.post(f'/retrieve/bulk-retrieve/{ws}', json={'queries': queries})
            self.assertEqual(response.status_code, 422)
        self.assertFalse(self.calls)

    async def test_strict_and_bulk(self):
        for mode in ('similarity', 'recency', 'diversity'):
            response = await self.client.post(f'/retrieve/top-k/{ws}', json={'query':'dispatch', 'rerank_by':mode})
            self.assertEqual(response.json()['chunks'][0]['document_id'], 'd')
        response = await self.client.post(f'/retrieve/bulk-retrieve/{ws}', json={'queries':['dispatch','alert']})
        self.assertEqual(len(response.json()['results']), 2)
        self.assertEqual(len(self.calls), 5)
        self.assertNotIn(threading.get_ident(), self.calls)

    async def test_unavailable_dependency(self):
        self.store.search_similar.side_effect = TimeoutError('private provider detail')
        for route, payload in [('top-k', {'query': 'dispatch'}), ('bulk-retrieve', {'queries': ['dispatch']})]:
            response = await self.client.post(f'/retrieve/{route}/{ws}', json=payload)
            self.assertEqual(response.status_code, 503)
            self.assertNotIn('private provider detail', response.text)

    async def test_stats(self):
        db.execute.return_value.one.return_value = (4, 3)
        response = await self.client.get(f'/retrieve/stats/{ws}')
        self.assertEqual(response.json()['indexing_percentage'], 75)

    async def test_degraded_search_not_cached(self):
        cache = AsyncMock()
        cache.get.return_value = None
        note = SemanticSearchResult(uuid4(), uuid4(), 'Queue', 'Queue', 'note', 'text',
                                    0, datetime.now(timezone.utc), 0, .95,
                                    highlights=[{'text': 'Queue', 'score': .95}],
                                    match_summary={'matched_chunk_count': 1})
        actual = SemanticSearchService(rag.RAGRetriever(), MagicMock())
        actual._search_postgresql = AsyncMock(return_value=[note])
        actual.log_search_execution = AsyncMock(return_value='partial')
        self.store.search_similar.side_effect = TimeoutError('unavailable')
        with patch.object(search, 'get_redis', AsyncMock(return_value=cache)), \
             patch.object(search, 'get_semantic_search_service', return_value=actual):
            response = await self.client.get('/search/semantic?q=queue')
            self.assertEqual(response.status_code, 200, response.text)
            self.assertTrue(response.json()['degraded'])
            self.assertEqual(response.json()['results'][0]['document_title'], 'Queue')
            actual._search_postgresql.return_value = []
            response = await self.client.get('/search/semantic?q=queue')
            self.assertEqual(response.status_code, 503)
        cache.setex.assert_not_awaited()

    async def test_hydration_checks_workspace_and_document(self):
        service = SemanticSearchService(None, MagicMock())
        chunk_id = uuid4()
        chunk = SimpleNamespace(chunk_id=chunk_id, document_id=uuid4())
        row = SimpleNamespace(id=chunk_id)
        db.execute.return_value.all.return_value = [(row, SimpleNamespace(id=uuid4()))]
        result = await service._hydrate_document_chunks(db, [chunk], ws)
        self.assertEqual(result, [])
        sys.modules['app.database.models'].Document.workspace_id.__eq__.assert_any_call(ws)

    def test_vector_store_distinguishes_missing_collection_and_outage(self):
        store = vectors.VectorDBClient(require_qdrant=False, embedding_dim=128)
        store.is_connected = True
        store.client = MagicMock()
        store.get_collection_dimension = MagicMock(return_value=128)
        missing = RuntimeError('collection not found')
        missing.status_code = 404
        store.client.query_points.side_effect = [missing, ValueError('provider failed')]
        self.assertEqual(store.search_similar('new', list(range(128))), [])
        with self.assertLogs('local_vectors', level='ERROR'), self.assertRaises(ValueError):
            store.search_similar('new', list(range(128)))

    async def test_cold_start_unavailable(self):
        with patch.object(top, 'get_vector_db_client', side_effect= RuntimeError('offline')):
            response = await self.client.post(f'/retrieve/bulk-retrieve/{ws}', json={'queries': ['dispatch']})
            self.assertEqual(response.status_code, 503)

    async def test_cache_timing(self):
        cache = AsyncMock()
        cache.get.return_value = None
        service.search.return_value = SimpleNamespace(results=[], search_log_id='old-log', strategy='no_results')
        with patch.object(search, 'get_redis', AsyncMock(return_value=cache)):
            first = (await self.client.get('/search/semantic?q=queue')).json()
            self.assertFalse(first['cached'])
            cached = json.loads(cache.setex.await_args.args[2])
            self.assertNotIn('took_ms', cached)
            cache.get.return_value = json.dumps(dict(cached, took_ms=987654))
            second = (await self.client.get('/search/semantic?q=queue')).json()
            self.assertTrue(second['cached'])
            self.assertEqual(second['search_log_id'], 'new-log')
            self.assertNotEqual(second['took_ms'], 987654)


if __name__ == '__main__':
    logging.disable(logging.WARNING)
    unittest.main()
