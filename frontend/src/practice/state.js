/** Pure state of the practice panel: what the student sees before and after each attempt.
 *
 * The server (/api/learning) is the source of truth for sessions; this module only decides which
 * controls to show for the deployment's study condition (see docs/study.md) and keeps the view model.
 */
export const CONDITIONS = ['full', 'no_try_first', 'no_feedback', 'answer_first'];
export const MAX_HINTS = 2;      // the reviewed bank ships two instructor-reviewed hints
export const MAX_ATTEMPTS = 8;
export const MIN_ANSWER_CHARS = 10;

export function initialState() {
  return { view: 'catalogue', catalogue: null, session: null, busy: false, error: null };
}

export function reduce(state, event) {
  switch (event.type) {
    case 'busy':
      return { ...state, busy: true, error: null };
    case 'catalogue':
      return { ...state, view: 'catalogue', catalogue: event.catalogue, session: null, busy: false, error: null };
    case 'session':
      return { ...state, view: 'session', session: event.session, busy: false, error: null };
    case 'closed':
      return { ...state, view: 'catalogue', session: null, busy: false, error: null };
    case 'error':
      return { ...state, busy: false, error: event.message };
    default:
      return state;
  }
}

export function condition(catalogue) {
  const value = catalogue?.study?.condition;
  return CONDITIONS.includes(value) ? value : 'full';
}

/** Hints exist only when feedback is part of the condition and the student has tried since the last hint. */
export function canHint(session, cond = 'full') {
  if (!session || session.exposed) return false;
  if (cond === 'no_feedback' || cond === 'answer_first') return false;
  if (typeof session.canHint === 'boolean') return session.canHint;
  return session.hintCount < MAX_HINTS && session.attempts > session.hintCount;
}

export function canExplain(session) {
  return Boolean(session && session.canExplain && !session.exposed);
}

export function canAttempt(session, answer) {
  return Boolean(session) && session.attempts < MAX_ATTEMPTS && answer.trim().length >= MIN_ANSWER_CHARS;
}

export function showsFeedback(cond) {
  return cond !== 'no_feedback' && cond !== 'answer_first';
}

export function describeCondition(cond, lang = 'en') {
  const en = {
    full: 'Try first. Choose an instructor-reviewed question, answer in your own words, then use criterion feedback and staged hints to revise.',
    no_try_first: 'The explanation is shown first; feedback and hints follow your attempts.',
    no_feedback: 'Try first; each attempt is answered with the reference answer.',
    answer_first: 'The reference answer is shown first.',
  };
  const zh = {
    full: '先尝试：提示和讲解在作答之后解锁。',
    no_try_first: '先展示讲解；作答后仍有反馈和提示。',
    no_feedback: '先尝试；每次作答后直接给出参考答案。',
    answer_first: '先展示参考答案。',
  };
  return (lang === 'zh' ? zh : en)[cond] || en.full;
}

export function stateLabel(state, lang = 'en') {
  const en = { needs_revision: 'reasoning needs revision', understood: 'criteria met on this attempt', partial: 'partially demonstrated', misunderstood: 'possible misconception', misconception: 'possible misconception', uncertain: 'more evidence needed', nonattempt: 'own reasoning needed', unassessed: 'not assessed yet',
               correct: 'met', met: 'met', missing: 'missing', incorrect: 'needs revision' };
  const zh = { understood: '本次达到标准', partial: '部分体现', misunderstood: '可能存在误解', misconception: '可能存在误解', uncertain: '需要更多依据', nonattempt: '请写出自己的推理', unassessed: '尚未评估',
               correct: '满足', met: '满足', missing: '缺失', incorrect: '需要修正' };
  return (lang === 'zh' ? zh : en)[state] || state;
}
