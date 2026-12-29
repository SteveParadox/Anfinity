"""Offline by default. Live mode uploads synthetic documents to a disposable loopback API."""
import argparse, asyncio, hashlib, json, math, os, random, time, uuid
from collections import Counter
from pathlib import Path
import httpx
import subprocess
import platform
import re

SEED = 29122026

def corpus(n):
    rng = random.Random(SEED)
    docs = []
    for i in range(n):
        code = f'{i:05d}'
        region = rng.choice(['central','western','eastern','southern','northern'])
        delay = rng.randrange(2,181)
        body = (f'# Dispatch policy for depot {code}\n\nDepot {code} serves the {region} region. '
                f'After a dispatch timeout at depot {code}, wait {delay} minutes before retrying. '
                'Record the outcome in the shift log and notify the dispatch lead if the second attempt fails.\n')
        docs.append(dict(file=f'depot-{code}.md',body=body,minutes=delay))
    ids = random.Random(SEED+1).sample(range(n),100)
    queries = [dict(q=f'How many minutes should depot {i:05d} wait before retrying a timed-out dispatch?',
                    target=docs[i]['file'],minutes=docs[i]['minutes']) for i in ids]
    return docs, queries

def save(path, obj):
    path.write_text(json.dumps(obj,indent=2)+'\n')

def stats(vals):
    if not vals: return {'n':0}
    s = sorted(vals)
    return dict(n=len(s),**{f'p{p}_ms':round(s[math.ceil(len(s)*p/100)-1],4) for p in (50,95,99)})

async def batch(seq,c,fn):
    gate = asyncio.Semaphore(c)
    async def each(item):
        async with gate:
            return await fn(item)
    return await asyncio.gather(*(each(item) for item in seq))

def summary(rows):
    valid = [r for r in rows if not r.get('error')]
    hits = sum(r['hit'] for r in valid)
    return dict(attempts=len(rows),successful=len(valid),failures=dict(Counter(r['error'] for r in rows if r.get('error'))),
                recall_at_10=hits/len(valid) if valid else None, hits_per_attempt=hits/len(rows),
                latency=stats([r['ms'] for r in valid]),
                cache_hit=stats([r['ms'] for r in valid if r['cached']]),
                cache_miss=stats([r['ms'] for r in valid if not r['cached']]),
                empty=sum(not r['ids'] for r in valid))

def answer_signals(body, expected):
    """Validate an answer separately from its grounding and correctness."""
    answer = body.get('answer')
    sources = body.get('sources')
    confidence = body.get('confidence')
    if (not isinstance(answer, str) or not answer.strip() or not body.get('answer_id')
            or not isinstance(sources, list) or type(confidence) not in (int, float)
            or not 0 <= confidence <= 1):
        raise ValueError('bad answer')
    ids = set()
    for source in sources:
        if not isinstance(source, dict) or not isinstance(source.get('document_id'), str):
            raise ValueError('bad source')
        ids.add(source['document_id'])
    if ids - expected:
        raise RuntimeError('Unrecognized answer source. Reject run.')
    return ids, bool(ids and confidence > 0 and "couldn't find enough reliable information" not in answer.lower())


async def run(a,client,docs,queries):
    with (a.out/'events.jsonl').open('x', buffering=1) as log:
        return await measure(a, client, docs, queries, log)


async def measure(a, client, docs, queries, log):
    out, c, ws = a.out, a.concurrency, str(a.workspace)
    scope = {'workspace_id': ws}
    def record(evt,**kw):
        log.write(json.dumps(dict(event=evt,unix_s=time.time(),**kw))+'\n')
    async def request(method,path,**kwargs):
        t = time.perf_counter()
        try:
            r = await client.request(method,path,**kwargs)
            ms = (time.perf_counter()-t)*1000
            if not r.is_success: return ms,None,'http_'+str(r.status_code)
            obj = r.json()
            if not isinstance(obj,dict): return ms,None,'bad_payload'
            return ms,obj,None
        except (httpx.HTTPError,ValueError) as e:
            return (time.perf_counter()-t)*1000,None,type(e).__name__
    async def listing(page=1):
        ms,obj,err = await request('GET','/documents',params={**scope,'page_size':100,'page':page})
        record('poll',page=page,ms=ms,error=err)
        if err or not isinstance(obj.get('items'),list): raise RuntimeError(err or 'bad listing')
        return obj
    if (await listing())['total'] != 0: raise RuntimeError('Use a fresh, empty benchmark workspace')
    async def upload(doc):
        ms,obj,err = await request('POST','/documents/upload',params=scope,
            files={'file':(doc['file'],doc['body'].encode(),'text/markdown')})
        obj = obj or {}
        if not err and (not obj.get('id') or obj.get('workspace_id')!=ws): err='bad_upload'
        if not err and obj.get('status') not in ('pending', 'processing', 'indexed', 'failed'):
            err = 'bad_upload_status'
        record('upload',file=doc['file'],ms=ms,error=err,id=obj.get('id'),status=obj.get('status'))
        return None if err else obj['id']
    t0 = time.perf_counter()
    ids = await batch(docs,c,upload)
    mapping = {d['file']:i for d,i in zip(docs,ids) if i}
    save(out/'ids.json',mapping)
    expected = set(mapping.values())
    if len(expected) != len(docs):
        save(out/'ingestion.json',dict(attempted=len(docs),accepted=len(expected),
             errors=len(docs)-len(mapping),duplicate_ids=len(mapping)-len(expected)))
        raise RuntimeError('Upload errors or duplicate IDs. No retrieval score.')
    states = {}
    while expected:
        seen = set()
        for page in range(1,math.ceil(len(expected)/100)+1):
            obj = await listing(page)
            if obj['total']!=len(expected): raise RuntimeError('Corpus size changed, reject run')
            for row in obj['items']:
                key = row['id']
                if key not in expected or key in seen: raise RuntimeError('Unexpected or duplicate document')
                seen.add(key)
                if states.get(key)!=row['status']:
                    states[key]=row['status']
                    record('state',id=key,status=row['status'],elapsed_s=time.perf_counter()-t0)
        if seen != expected: raise RuntimeError('Incomplete document listing')
        if all(states.get(k) in ('indexed','failed') for k in expected): break
        if time.perf_counter()-t0 >= a.deadline: break
        await asyncio.sleep(2)
    elapsed = time.perf_counter()-t0
    indexed = sum(s=='indexed' for s in states.values())
    ingestion = dict(attempted=len(docs),accepted=len(expected),indexed=indexed,failed=sum(s=='failed' for s in states.values()),
        unresolved=sum(states.get(k) not in ('failed','indexed') for k in expected),elapsed_s=elapsed,
        indexed_per_s=indexed/elapsed)
    save(out/'ingestion.json',ingestion)
    if indexed!=len(docs): raise RuntimeError('Incomplete indexing. No retrieval score.')
    async def search(item, started=None):
        phase,i,q=item
        ms,obj,err=await request('GET','/search/semantic',params={**scope,'q':q['q'],'limit':10})
        row=dict(phase=phase,i=i,ms=ms,error=err,target=mapping[q['target']])
        if started is not None:
            row['elapsed_ms'] = (time.perf_counter()-started)*1000
        if not err and obj.get('degraded'):
            row['error'] = err = 'partial_search'
        if not err:
            try:
                if not isinstance(obj['results'], list) or len(obj['results']) > 10:
                    raise ValueError()
                found = [str(r['document_id']) for r in obj['results']]
                if not isinstance(obj['cached'],bool) or obj.get('query')!=q['q']: raise ValueError()
                if set(found)-expected: raise RuntimeError('Unexpected document ID in search. Reject run.')
                row.update(ids=found,hit=row['target'] in found,cached=obj['cached'],search_log_id=obj.get('search_log_id'))
            except (KeyError,TypeError,ValueError): row['error']='bad_payload'
        record('search',**row)
        return row
    report = {}
    for phase,reps in [('first',1),('repeat',10)]:
        rows=[]
        for rep in range(reps):
            rows.extend(await batch([(phase,100*rep+i,q) for i,q in enumerate(queries)],c,search))
        report[phase]=summary(rows)
        save(out/'search.json',report)
    if a.paired:
        async def pair(i):
            q=queries[i]
            t=time.perf_counter()
            async def answer():
                result = await request('POST', '/query', json={
                    **scope, 'query': q['q'], 'top_k': 10, 'include_sources': True,
                })
                return (*result, (time.perf_counter()-t)*1000)
            s, (ms, body, err, answer_elapsed) = await asyncio.gather(search(('paired', i, q), t), answer())
            both = max(s['elapsed_ms'], answer_elapsed)
            body = body or {}
            ids, has_evidence = set(), False
            if not err:
                try:
                    ids, has_evidence = answer_signals(body, expected)
                except ValueError:
                    err = 'bad_payload'
            # A source ID plus a literal unit match is an observable signal only.
            # Neither a 2xx response nor this proxy scores factual correctness.
            source_hit = mapping[q['target']] in ids
            minute_hit = bool(re.search(rf"(?<![.\d]){q['minutes']}\s+minutes?\b", str(body.get('answer','')), re.I))
            row=dict(i=i,ms=ms,pair_ms=both,error=err,search_error=s['error'],cached=s.get('cached'),
                     source_hit=source_hit, minute_hit=minute_hit, has_evidence=has_evidence,
                     first_ms=min(answer_elapsed,s['elapsed_ms']),
                     answer_id=body.get('answer_id'),model_used=body.get('model_used'),tokens=body.get('tokens_used'))
            record('pair',**row)
            return row
        paired=await batch(range(100),c,pair)
        ok=[r for r in paired if not r['search_error'] and not r['error']]
        save(out/'paired.json',dict(attempts=len(paired),both_http_ok=len(ok),
           http_or_schema_failures=sum(bool(r['error']) for r in paired),
           search_failures=sum(bool(r['search_error']) for r in paired),
           without_evidence=sum(not r['has_evidence'] for r in ok),
           source_and_minutes=sum(r['has_evidence'] and r['source_hit'] and r['minute_hit'] for r in ok),
           first_response=stats([r['first_ms'] for r in ok]),
           answer=stats([r['ms'] for r in ok]),both=stats([r['pair_ms'] for r in ok])))
        if len(ok) != len(paired):
            raise RuntimeError('Pair failures recorded. Inspect paired.json.')
    if any(section['failures'] for section in report.values()):
        raise RuntimeError('Search failures recorded. Inspect search.json.')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    p.add_argument('--size',type=int,choices=[100,1000,10000],default=100)
    p.add_argument('--concurrency',type=int,choices=[1,5,20],default=1)
    p.add_argument('--workspace',type=uuid.UUID)
    p.add_argument('--live-local',action='store_true')
    p.add_argument('--paired',action='store_true',help='Also run 100 answer requests alongside searches')
    p.add_argument('--deadline',type=int,default=7200,help='Stop polling unfinished jobs after this many seconds since first upload')
    a=p.parse_args()
    if a.live_local and (not a.workspace or not os.getenv('ANFINITY_TEST_TOKEN')):
        p.error('Live mode needs a fresh workspace UUID and ANFINITY_TEST_TOKEN')
    root = Path(__file__).resolve().parents[2]
    sha = subprocess.check_output(['git','rev-parse','HEAD'], cwd=root, text=True).strip()
    a.out.mkdir(parents=True, exist_ok=False)
    docs,queries=corpus(a.size)
    save(a.out/'fixture.json',dict(documents=docs,queries=queries))
    save(a.out/'run.json',dict(driver_checkout=sha,python=platform.python_version(),seed=SEED,concurrency=a.concurrency,size=a.size,paired=a.paired,
         mode='loopback' if a.live_local else 'fixture only',deadline_s=a.deadline,
         fixture_sha256=hashlib.sha256((a.out/'fixture.json').read_bytes()).hexdigest()))
    if not a.live_local: return
    async def live():
        async with httpx.AsyncClient(base_url='http://127.0.0.1:8080',trust_env=False,timeout=300,
            headers={'Authorization':'Bearer '+os.environ['ANFINITY_TEST_TOKEN']}) as client:
            await run(a,client,docs,queries)
    asyncio.run(live())

if __name__=='__main__': main()
