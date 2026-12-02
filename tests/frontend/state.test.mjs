import { test } from 'node:test';
import assert from 'node:assert/strict';
import { canAttempt, canExplain, canHint, condition, describeCondition, initialState, reduce, showsFeedback } from '../../frontend/src/practice/state.js';

const session = (overrides = {}) => ({ session: 's1', attempts: 0, hintCount: 0, exposed: false, canExplain: false, state: 'unassessed', feedback: [], hints: [], ...overrides });

test('reducer moves between catalogue and session views', () => {
  let state = initialState();
  state = reduce(state, { type: 'busy' });
  assert.equal(state.busy, true);
  state = reduce(state, { type: 'catalogue', catalogue: { concepts: [], study: { condition: 'full' } } });
  assert.equal(state.view, 'catalogue');
  state = reduce(state, { type: 'session', session: session() });
  assert.equal(state.view, 'session');
  state = reduce(state, { type: 'error', message: 'nope' });
  assert.deepEqual([state.busy, state.error], [false, 'nope']);
  state = reduce(state, { type: 'closed' });
  assert.deepEqual([state.view, state.session], ['catalogue', null]);
});

test('hint gate follows try-first and the study condition', () => {
  assert.equal(canHint(session(), 'full'), false);                                  // no attempt yet
  assert.equal(canHint(session({ attempts: 1 }), 'full'), true);
  assert.equal(canHint(session({ attempts: 1, hintCount: 1 }), 'full'), false);     // one hint per attempt
  assert.equal(canHint(session({ attempts: 3, hintCount: 2 }), 'full'), false);     // two reviewed hints
  assert.equal(canHint(session({ attempts: 1 }), 'no_feedback'), false);
  assert.equal(canHint(session({ attempts: 1 }), 'answer_first'), false);
  assert.equal(canHint(session({ attempts: 1, exposed: true }), 'full'), false);
  assert.equal(canHint(session({ attempts: 2, canHint: false, state: 'nonattempt' }), 'full'), false);
  assert.equal(canHint(session({ attempts: 3, hintCount: 2, canHint: true, hintsTotal: 3 }), 'full'), true);
});

test('explanation and attempt gates', () => {
  assert.equal(canExplain(session({ canExplain: true })), true);
  assert.equal(canExplain(session({ canExplain: true, exposed: true })), false);
  assert.equal(canAttempt(session(), 'short'), false);
  assert.equal(canAttempt(session(), 'a long enough answer'), true);
  assert.equal(canAttempt(session({ attempts: 8 }), 'a long enough answer'), false);
});

test('condition is read from the catalogue and described in both languages', () => {
  assert.equal(condition({ study: { condition: 'answer_first' } }), 'answer_first');
  assert.equal(condition({ study: { condition: 'bogus' } }), 'full');
  assert.equal(condition(null), 'full');
  assert.equal(showsFeedback('no_feedback'), false);
  assert.match(describeCondition('full', 'en'), /Try first/);
  assert.match(describeCondition('full', 'zh'), /先尝试/);
});
