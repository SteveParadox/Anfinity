import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { runInNewContext } from 'node:vm';

const ts = createRequire(import.meta.url)('typescript');
const source = readFileSync(new URL('../src/lib/api.ts', import.meta.url), 'utf8');
const { outputText } = ts.transpileModule(source.replaceAll('import.meta.env', 'env'), {
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS },
});

function client(fetch) {
  const exports = {};
  runInNewContext(outputText, {
    exports, fetch, env: { VITE_API_RETRY_DELAY: '1' },
    setTimeout, clearTimeout, performance, FormData, AbortController, URLSearchParams, DOMException,
    localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
    require(name) {
      assert.equal(name, './transformers');
      return {};
    },
  });
  return exports.api;
}

test('an older completion cannot cancel tracking for the next answer', async () => {
  const first = Promise.withResolvers();
  const second = Promise.withResolvers();
  const signals = [];
  const api = client((url, options) => {
    signals.push(options.signal);
    return signals.length === 1 ? first.promise : second.promise;
  });
  const a = api.query('first', 'ws');
  const b = api.query('second', 'ws');
  first.resolve(Response.json({}));
  await a;
  api.cancelRequest('/query', 'POST');
  second.resolve(Response.json({}));
  await b.catch(() => {});
  assert.equal(signals[1].aborted, true);
});

test('a late GET cannot refill a cleared cache or detach a newer request', async () => {
  const old = Promise.withResolvers();
  const fresh = Promise.withResolvers();
  let calls = 0;
  const api = client(() => ++calls === 1 ? old.promise : fresh.promise);
  const a = api.search('test', 'ws');
  api.setToken('new');
  const b = api.search('test', 'ws');
  old.resolve(Response.json({ query: 'old' }));
  await a.catch(() => {});
  const c = api.search('test', 'ws');
  fresh.resolve(Response.json({ query: 'current' }));
  await b;
  assert.equal((await c).query, 'current');
  assert.equal(calls, 2);
});

test('a failed POST /query is not replayed', async () => {
  let calls = 0;
  const api = client(async () => {
    calls++;
    return Response.json({ detail: 'unavailable' }, { status: 503 });
  });
  await assert.rejects(api.query('test', 'ws'), /unavailable/);
  assert.equal(calls, 1);
});

test('a late authentication error leaves the new session intact', async () => {
  const stale = Promise.withResolvers();
  const api = client(() => stale.promise);
  const request = api.search('test', 'ws');
  api.setToken('new');
  stale.resolve(Response.json({ detail: 'expired' }, { status: 401 }));
  await assert.rejects(request, { name: 'AbortError' });
  assert.equal(api.getToken(), 'new');
});

test('repeated searches get independent feedback log IDs', async () => {
  let calls = 0;
  const api = client(async () => Response.json({ search_log_id: String(++calls) }));
  const first = await api.search('test', 'ws');
  const second = await api.search('test', 'ws');
  assert.notEqual(first.search_log_id, second.search_log_id);
});
