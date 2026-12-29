"""Exercise the actual FastAPI routers with in-process substitutes for infrastructure."""
import json
import sys
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import httpx
from fastapi import FastAPI

from check_search import ROOT, module, rag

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
module('app.database.models', Document=MagicMock(), DocumentStatus=MagicMock(), User=object,
       Workspace=MagicMock(), WorkspaceMember=MagicMock(), WorkspaceSection=MagicMock())
module('app.database.session', get_db=session, log_session_query_metrics=MagicMock())
module('app.services.billing', enforce_entitlement_limit=AsyncMock(), increment_usage_counter=AsyncMock())
service = SimpleNamespace(log_search_execution=AsyncMock(return_value='new-log'), search=AsyncMock())
module('app.services.semantic_search', get_semantic_search_service=lambda: service, SemanticSearchResult=MagicMock())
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

app = FastAPI()
app.include_router(retrieval.router)
app.include_router(search.router)


class Routes(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url='http://test')
        self.addAsyncCleanup(self.client.aclose)
        db.scalar.return_value = ws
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
        db.scalar.return_value = None
        response = await self.client.post(f'/retrieve/top-k/{ws}', json={'query': 'dispatch'})
        self.assertEqual(response.status_code, 403)
        self.assertFalse(self.calls)

    async def test_strict_and_bulk(self):
        for mode in ('similarity', 'recency', 'diversity'):
            response = await self.client.post(f'/retrieve/top-k/{ws}', json={'query':'dispatch', 'rerank_by':mode})
            self.assertEqual(response.json()['chunks'][0]['document_id'], 'd')
        response = await self.client.post(f'/retrieve/bulk-retrieve/{ws}', json={'queries':['dispatch','alert']})
        self.assertEqual(len(response.json()['results']), 2)
        self.assertEqual(len(self.calls), 5)
        self.assertNotIn(threading.get_ident(), self.calls)

    async def test_stats(self):
        db.execute.return_value.one.return_value = (4, 3)
        response = await self.client.get(f'/retrieve/stats/{ws}')
        self.assertEqual(response.json()['indexing_percentage'], 75)

    async def test_cache_timing(self):
        cache = AsyncMock()
        cache.get.return_value = None
        service.search.return_value = SimpleNamespace(results=[], search_log_id='old-log')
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
    unittest.main()
