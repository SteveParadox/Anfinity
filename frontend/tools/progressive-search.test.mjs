import { test } from 'node:test';
import assert from 'node:assert/strict';
import { loadSearchPart } from '../src/lib/progressiveSearch.ts';

for (const first of ['matches', 'answer']) {
  test(first + ' appears while its sibling is pending and survives sibling failure', async () => {
    const controller = new AbortController();
    const slow = Promise.withResolvers();
    const state = {};
    const run = (key, fetcher) => loadSearchPart(controller.signal, fetcher, part => { state[key] = part; });
    const other = first === 'answer' ? 'matches' : 'answer';
    const running = run(other, () => slow.promise);
    await run(first, async () => first);
    assert.deepEqual(state[first], { status: 'ready', value: first });
    assert.equal(state[other].status, 'pending');
    slow.reject(new Error('unavailable'));
    await running;
    assert.equal(state[other].status, 'failed');
    assert.equal(state[first].value, first);
  });
}
test('superseded success and failure cannot overwrite the new result', async () => {
  const controller = new AbortController();
  const old = Promise.withResolvers();
  const events = [];
  const update = value => events.push(value);
  const one = loadSearchPart(controller.signal, () => old.promise, update);
  const two = loadSearchPart(controller.signal, async () => { throw new Error('late'); }, update);
  controller.abort();
  await loadSearchPart(new AbortController().signal, async () => 'new', update);
  old.resolve('old');
  await Promise.all([one, two]);
  assert.deepEqual(events, [{ status: 'pending' }, { status: 'pending' }, { status: 'pending' },
    { status: 'ready', value: 'new' }]);
});
test('already cancelled work never starts', async () => {
  await loadSearchPart(AbortSignal.abort(), assert.fail, assert.fail);
});
