import { test } from 'node:test';
import assert from 'node:assert/strict';
import { ApiError, postJSON } from '../../frontend/src/lib/api.js';
import { createLearningClient } from '../../frontend/src/practice/api.js';

function fakeFetch(status, body, calls) {
  return async (url, init) => {
    calls.push({ url, init });
    return { ok: status < 400, status, json: async () => body };
  };
}

test('postJSON sends JSON and returns the parsed body', async () => {
  const calls = [];
  const data = await postJSON('/api/x', { a: 1 }, { fetchImpl: fakeFetch(200, { ok: true }, calls), headers: { 'X-Test': '1' } });
  assert.deepEqual(data, { ok: true });
  assert.equal(calls[0].init.method, 'POST');
  assert.equal(calls[0].init.headers['Content-Type'], 'application/json');
  assert.equal(calls[0].init.headers['X-Test'], '1');
  assert.equal(JSON.parse(calls[0].init.body).a, 1);
});

test('postJSON raises ApiError with the server message', async () => {
  await assert.rejects(postJSON('/api/x', {}, { fetchImpl: fakeFetch(409, { error: 'Submit an attempt before the next hint' }, []) }),
                       (error) => error instanceof ApiError && error.status === 409 && /Submit an attempt/.test(error.message));
  await assert.rejects(postJSON('/api/x', {}, { fetchImpl: fakeFetch(500, null, []) }), /HTTP 500/);
});

test('lecture practice client scopes actions to the authenticated lecture endpoint', async () => {
  const calls = [];
  const client = createLearningClient({ language: 'zh', headers: () => ({ 'X-Classroom-Room': 'R' }), scope: { course: 'la', lecture: 'l1' }, fetchImpl: fakeFetch(200, { session: 's1' }, calls) });
  await client.start('c1', 'q1');
  await client.attempt('s1', 'my reasoning');
  await client.hint('s1');
  const bodies = calls.map((c) => JSON.parse(c.init.body));
  assert.deepEqual(bodies.map((b) => b.action), ['start', 'attempt', 'hint']);
  assert.deepEqual(bodies[0], { action: 'start', language: 'zh', course: 'la', lecture: 'l1', concept: 'c1', task: 'q1' });
  assert.equal(calls[0].init.headers['X-Classroom-Room'], 'R');
  assert.ok(calls.every((c) => c.url === '/api/lecture-practice'));
});
