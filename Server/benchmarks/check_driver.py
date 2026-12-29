"""Tests of the benchmark client only. No Anfinity server or network access."""
import asyncio, json, tempfile, unittest, uuid
from pathlib import Path
from types import SimpleNamespace
import httpx
from workspace_load import answer_signals,corpus,run,stats,summary

class DriverChecks(unittest.TestCase):
    def test_fixture(self):
        for n in (100,1000,10000):
            docs,queries=corpus(n)
            self.assertEqual(len(set(d['body'] for d in docs)),n)
            self.assertEqual(len(set(q['q'] for q in queries)),100)
            self.assertTrue({q['target'] for q in queries}<={d['file'] for d in docs})
    def test_statistics(self):
        self.assertEqual(stats(range(1,101)),dict(n=100,p50_ms=50,p95_ms=95,p99_ms=99))
        data=summary([dict(error='http_429'),dict(hit=True,ids=['1'],cached=True,ms=2),dict(hit=False,ids=[],cached=False,ms=3)])
        self.assertEqual(data['recall_at_10'],.5)
        self.assertEqual(data['hits_per_attempt'],1/3)
    def test_incomplete_corpus_blocks_search(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            options = SimpleNamespace(out=out, workspace=uuid.uuid4(), concurrency=1)
            def failed(req):
                if req.url.path == '/documents':
                    return httpx.Response(200, json={'total': 0, 'items': []})
                self.assertEqual(req.url.path, '/documents/upload')
                return httpx.Response(429)
            async def check():
                async with httpx.AsyncClient(transport=httpx.MockTransport(failed), base_url='http://fake.invalid') as client:
                    with self.assertRaisesRegex(RuntimeError, 'Upload errors'):
                        await run(options, client, corpus(100)[0][:1], [])
            asyncio.run(check())
            self.assertEqual(json.loads((out/'ingestion.json').read_text())['errors'], 1)
            self.assertFalse((out/'search.json').exists())

    def test_answer_schema_and_abstentions(self):
        payload = dict(answer='13 minutes', answer_id='a', confidence=.9, sources=[{'document_id':'d'}])
        self.assertEqual(answer_signals(payload, {'d'}), ({'d'}, True))
        for invalid in [dict(answer=' '), dict(sources=None), dict(sources=[{}]), dict(confidence=float('nan'))]:
            with self.assertRaises(ValueError):
                answer_signals({**payload, **invalid}, {'d'})
        with self.assertRaises(RuntimeError):
            answer_signals(payload, {'unrelated'})
        self.assertFalse(answer_signals(dict(payload, confidence=0), {'d'})[1])

    def test_flow(self):
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)
            a=SimpleNamespace(workspace=uuid.uuid4(),concurrency=5,deadline=60,paired=True,out=out)
            rows=[]
            seen=set()
            def fake(req):
                path=req.url.path
                if path=='/documents':
                    return httpx.Response(200,json=dict(items=rows,total=len(rows)))
                if path=='/documents/upload':
                    i=req.content.split(b'filename="depot-')[1][:5].decode()
                    rows.append(dict(id=i,status='indexed'))
                    return httpx.Response(200,json=dict(id=i,status='pending',workspace_id=str(a.workspace)))
                if path=='/search/semantic':
                    q=req.url.params['q']
                    first=q not in seen
                    seen.add(q)
                    return httpx.Response(200,json=dict(query=q,results=[dict(document_id=q.split()[5])],cached=not first))
                if path=='/query': return httpx.Response(200,json=dict(answer='stub',answer_id='stub',confidence=0,sources=[]))
                raise AssertionError(path)
            async def check():
                async with httpx.AsyncClient(transport=httpx.MockTransport(fake),base_url='http://fake.invalid') as client:
                    await run(a,client,*corpus(100))
            asyncio.run(check())
            j=json.loads((out/'search.json').read_text())
            self.assertEqual(j['first']['recall_at_10'],1)
            self.assertEqual(j['repeat']['cache_hit']['n'],1000)
            pairs = json.loads((out/'paired.json').read_text())
            self.assertEqual(pairs['both_http_ok'],100)
            self.assertEqual(pairs['without_evidence'],100)
            self.assertEqual(pairs['source_and_minutes'],0)
            self.assertLessEqual(pairs['first_response']['p95_ms'], pairs['both']['p95_ms'])
if __name__=='__main__': unittest.main()
