import { useEffect, useReducer, useRef, useState } from 'preact/hooks';
import { Source } from './Source.jsx';
import { t } from '../lib/i18n.js';
import { canAttempt, canExplain, canHint, condition, describeCondition, initialState, MAX_ATTEMPTS, reduce, showsFeedback, stateLabel } from './state.js';

function Error({ message }) {
  return message ? <p class="sm-error" role="alert">{message}</p> : null;
}

function Catalogue({ catalogue, onStart, lang }) {
  if (!catalogue) return null;
  if (!catalogue.concepts?.length) {
    return <p class="sm-muted">{t('No published questions yet. Your instructor must review and publish this lecture’s questions before you can practice.', '这份讲义还没有已审核的练习题。', lang)}</p>;
  }
  return (
    <div class="sm-catalogue">
      {catalogue.concepts.map((concept) => (
        <section class="sm-concept" key={concept.id}>
          <h3>{concept.title} <span class="sm-page">{t('slide', '第', lang)} {concept.page}{t('', ' 页', lang)}</span></h3>
          {concept.objective ? <p class="sm-muted">{concept.objective}</p> : null}
          <div class="sm-tasks">
            {concept.tasks.map((task) => (
              <button type="button" class="sm-task" key={task.id} onClick={() => onStart(concept.id, task.id)}>
                {t({ explain: 'Explain', apply: 'Apply', counterexample: 'Counterexample', contrast: 'Contrast', diagnose: 'Find the error' }[task.kind] || task.kind,
                   { explain: '解释', apply: '应用', counterexample: '反例', contrast: '对比', diagnose: '诊断错误' }[task.kind] || task.kind, lang)}
              </button>
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}

const criterionLabels = {
  met: 'Met', correct: 'Met', partial: 'Partly', missing: 'Missing',
  uncertain: 'Uncertain', incorrect: 'Needs revision',
};
const hintStages = ['Evidence', 'Reasoning cue', 'Partial step'];

function Criterion({ item }) {
  const row = <>
    <span>{item.label}</span>
    <strong class="sm-criterion-status">{criterionLabels[item.status] || item.status}</strong>
  </>;
  if (!item.quote) return <div class="sm-criterion" data-status={item.status}><div class="sm-criterion-row">{row}</div></div>;
  return <details class="sm-criterion" data-status={item.status}>
    <summary class="sm-criterion-row" title="Show quotation from your answer">{row}</summary>
    <blockquote aria-label="Quotation from your answer">“{item.quote}”</blockquote>
  </details>;
}

function Feedback({ session, lang }) {
  const items = session.state === 'nonattempt' ? [] : session.feedback || [];
  const staged = session.hintsTotal === hintStages.length;
  return (
    <section class="sm-card sm-feedback" aria-live="polite" aria-labelledby="practiceFeedback">
      <h3 class="sm-kicker" id="practiceFeedback">Criterion feedback</h3>
      {session.attempts > 0 && <p class={items.length ? 'sm-sr-only' : 'sm-caption'}>
        {stateLabel(session.state, lang)} · Attempt {session.attempts}
      </p>}
      {!session.attempts && <p class="sm-caption">Check your answer to see how it meets each criterion.</p>}
      {items.map((item, i) => <Criterion key={session.attempts + '-' + i} item={item} />)}
      {session.hints?.length > 0 && <div class="sm-hints">
        {session.hints.map((hint, i) => <p key={i}>
          <strong title={staged ? hintStages[i] : undefined}>{session.hints.length > 1 ? 'Hint ' + (i + 1) : 'Hint'}:</strong> {hint}
        </p>)}
      </div>}
    </section>
  );
}

function Session({ session, cond, busy, lang, route, onAttempt, onHint, onExplain, onOpenSlide }) {
  const [answer, setAnswer] = useState('');
  const [lastAnswer, setLastAnswer] = useState('');
  const input = useRef(null);
  const normalize = value => value.trim().toLowerCase().replace(/\s+/g, ' ');
  const ready = canAttempt(session, answer) && normalize(answer) !== normalize(lastAnswer);
  const feedback = showsFeedback(cond);
  const hintAvailable = canHint(session, cond);
  const explainAvailable = canExplain(session);
  const hintHelp = !session.attempts ? 'Check your reasoning first to unlock a hint.' :
    'Revise your reasoning and check your answer before requesting another hint.';
  useEffect(() => {
    if (session.hintCount) input.current?.focus({ preventScroll: true });
  }, [session.hintCount]);
  const submit = async event => {
    event.preventDefault();
    if (!busy && ready && await onAttempt(answer)) setLastAnswer(answer);
  };
  return (
    <div class="sm-session" aria-busy={busy}>
      <Source session={session} route={route} onOpenSlide={onOpenSlide} />
      <div class="sm-response">
        <section class="sm-card sm-question-card" aria-labelledby="practiceQuestion">
          <h3 class="sm-question" id="practiceQuestion">{session.question}</h3>
          {session.stimulus && <blockquote class="sm-stimulus">{session.stimulus}</blockquote>}
          <form class="sm-attempt" onSubmit={submit}>
            <label class="sm-sr-only" for="practiceReasoning">{session.attempts ? 'Revise your reasoning' : 'Your reasoning'}</label>
            <textarea id="practiceReasoning" ref={input} maxLength={4000} rows={4} value={answer} disabled={busy}
              onInput={event => setAnswer(event.currentTarget.value)}
              placeholder="Explain your reasoning in your own words (at least 10 characters)." />
            <div class="sm-actions">
              <button type="submit" class="sm-primary" disabled={busy || !ready}>Check answer</button>
              {feedback && <button type="button" disabled={busy || !hintAvailable} onClick={onHint}
                title={hintAvailable ? 'Request a hint for this answer' : hintHelp}>Get a hint</button>}
              {explainAvailable && <button type="button" disabled={busy} onClick={onExplain}>Show explanation</button>}
            </div>
          </form>
          {session.message && <p class="sm-caption" role="status">{session.message}</p>}
          {session.attempts >= MAX_ATTEMPTS && <p class="sm-caption" role="status">Attempt limit reached. Return to all questions to start again.</p>}
        </section>
        {feedback && <Feedback session={session} lang={lang} />}
        {session.exposed && <section class="sm-card sm-explanation">
          <h3 class="sm-kicker">Worked answer</h3><p>{session.answer}</p>
        </section>}
      </div>
    </div>
  );
}

export function Panel({ client, lang, lecture, route, navigate, onClose }) {
  const [state, dispatch] = useReducer(reduce, undefined, initialState);
  const heading = useRef(null);
  const location = [...new Set([lecture.course, lecture.title].filter(Boolean).map(name => name.replaceAll('_', ' ')))].join(' · ');
  const run = async action => {
    dispatch({ type: 'busy' });
    try {
      return await action();
    } catch (error) {
      dispatch({ type: 'error', message: error.message || String(error) });
      return null;
    }
  };
  const load = () => run(async () => dispatch({ type: 'catalogue', catalogue: await client.catalogue() }));
  useEffect(() => { load(); }, []);
  const cond = condition(state.catalogue);
  const session = state.session;
  useEffect(() => {
    heading.current?.closest('dialog')?.scrollTo(0, 0);
    heading.current?.focus({ preventScroll: true });
  }, [session?.session]);
  const update = (promise, showSource = false) => run(async () => {
    const next = await promise;
    if (showSource) navigate(next.page);
    dispatch({ type: 'session', session: next });
    return next;
  });
  const back = () => {
    client.forget(session.session).catch(() => {});
    dispatch({ type: 'closed' });
  };
  const tasks = state.catalogue?.concepts?.flatMap(c => c.tasks) || [];
  const position = session ? tasks.findIndex(task => task.id === session.task) + 1 : 0;
  return (
    <div class="sm-practice" data-condition={cond}>
      <header class="sm-header">
        <div>
          <div class="sm-context">
            {session && <><button type="button" class="sm-text-button" disabled={state.busy} onClick={back}>← All questions</button><span>·</span></>}
            <button type="button" class="sm-text-button" onClick={onClose} title="Return to lecture">{location || 'Return to lecture'}</button>
          </div>
          <h2 id="practiceTitle" ref={heading} tabIndex={-1}>{session ? 'Guided practice: ' + session.title : 'Published questions'}</h2>
        </div>
        {session && position > 0 ? <span class="sm-counter">Question {position} of {tasks.length}</span> :
          <button type="button" class="sm-close" onClick={onClose}>Return to lecture</button>}
      </header>
      <Error message={state.error} />
      {session ? <Session key={session.session} session={session} cond={cond} busy={state.busy} lang={lang} route={route}
        onAttempt={answer => update(client.attempt(session.session, answer))}
        onHint={() => update(client.hint(session.session))}
        onExplain={() => update(client.explain(session.session))}
        onOpenSlide={page => { navigate(page); onClose(); }} /> :
        <>
          <div class="sm-catalogue-intro">
            <p class="sm-condition">{describeCondition(cond, lang)}</p>
            <p class="sm-caption">Your answers are sent to the configured AI provider. Private practice expires after 30 minutes and is not stored in the course database.</p>
            {state.catalogue?.study?.enabled && state.catalogue.study.information && <a href={state.catalogue.study.information} target="_blank" rel="noopener">About this study</a>}
          </div>
          {state.error && !state.catalogue && <button class="sm-task" onClick={load} disabled={state.busy}>Reload questions</button>}
          <Catalogue catalogue={state.catalogue} lang={lang} onStart={(concept, task) => { if (!state.busy) update(client.start(concept, task), true); }} />
        </>}
      {state.busy && <p class="sm-busy" role="status">Working…</p>}
    </div>
  );
}
