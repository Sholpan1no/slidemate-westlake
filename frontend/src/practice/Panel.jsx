import { useEffect, useReducer, useState } from 'preact/hooks';
import { t } from '../lib/i18n.js';
import { canAttempt, canExplain, canHint, condition, describeCondition, initialState, reduce, showsFeedback, stateLabel } from './state.js';

function Error({ message }) {
  return message ? <p class="sm-error" role="alert">{message}</p> : null;
}

function Catalogue({ catalogue, onStart, lang }) {
  if (!catalogue) return <p class="sm-muted">{t('Loading…', '加载中…', lang)}</p>;
  if (!catalogue.concepts?.length) {
    return <p class="sm-muted">{t('No reviewed questions for this lecture yet.', '这份讲义还没有已审核的练习题。', lang)}</p>;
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

function Feedback({ session, lang }) {
  if (!session.attempts) return null;
  return (
    <section class="sm-feedback" aria-live="polite">
      <p class="sm-state" data-state={session.state}>
        {stateLabel(session.state, lang)} · {t('attempts', '尝试', lang)} {session.attempts}
      </p>
      {session.feedback.map((item, index) => (
        <div class="sm-criterion" key={index} data-status={item.status}>
          <span class="sm-criterion-label">{item.label}</span>
          <span class="sm-criterion-status">{stateLabel(item.status, lang)}</span>
          {item.quote ? <blockquote>{item.quote}</blockquote> : null}
        </div>
      ))}
    </section>
  );
}

function Session({ session, cond, busy, lang, onAttempt, onHint, onExplain, onBack, onNavigate }) {
  const [answer, setAnswer] = useState('');
  const feedback = showsFeedback(cond);
  return (
    <div class="sm-session">
      <button type="button" class="sm-link" onClick={onBack}>← {t('All questions', '全部题目', lang)}</button>
      <p class="sm-muted">
        {session.title} · <button type="button" class="sm-link" onClick={() => onNavigate(session.page)}>{t('go to slide', '跳到第', lang)} {session.page}{t('', ' 页', lang)}</button>
      </p>
      <p class="sm-question">{session.question}</p>
      {session.stimulus ? <blockquote>{session.stimulus}</blockquote> : null}
      {session.message ? <p role="status">{session.message}</p> : null}
      {session.exposed ? (
        <section class="sm-explanation">
          <h4>{t('Worked answer', '参考解答', lang)}</h4>
          <p>{session.answer}</p>
        </section>
      ) : null}
      {feedback ? <Feedback session={session} lang={lang} /> : null}
      {session.hints?.length ? (
        <section class="sm-hints">
          {session.hints.map((hint, index) => <p key={index}><strong>{t('Hint', '提示', lang)} {index + 1}.</strong> {hint}</p>)}
        </section>
      ) : null}
      <form class="sm-attempt" onSubmit={(event) => { event.preventDefault(); if (canAttempt(session, answer)) onAttempt(answer); }}>
        <textarea rows={4} value={answer} disabled={busy} aria-label={t('Your reasoning', '你的推理', lang)} onInput={(event) => setAnswer(event.currentTarget.value)}
                  placeholder={t('Explain your reasoning in your own words (at least 10 characters).', '用自己的话写出你的推理（至少 10 个字符）。', lang)} />
        <div class="sm-actions">
          <button type="submit" class="sm-primary" disabled={busy || !canAttempt(session, answer)}>{t('Submit attempt', '提交作答', lang)}</button>
          <button type="button" disabled={busy || !canHint(session, cond)} onClick={onHint}>{t('Hint', '提示', lang)}</button>
          <button type="button" disabled={busy || !canExplain(session)} onClick={onExplain}>{t('Show explanation', '查看讲解', lang)}</button>
        </div>
      </form>
    </div>
  );
}

export function Panel({ client, lang, navigate, onClose }) {
  const [state, dispatch] = useReducer(reduce, undefined, initialState);
  const run = async (action) => {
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
  const update = (promise) => run(async () => dispatch({ type: 'session', session: await promise }));
  return (
    <div class="sm-practice" data-condition={cond}>
      <header class="sm-header">
        <h2>{t('Practice', '练习', lang)}</h2>
        <button type="button" class="sm-close" aria-label={t('Close', '关闭', lang)} onClick={onClose}>×</button>
      </header>
      <p class="sm-condition">{describeCondition(cond, lang)}</p>
      <p class="sm-muted">{t('Your answers are sent to the configured AI provider. Private practice expires after 30 minutes and is not stored in the course database.', '你的作答会发送给已配置的 AI 服务商。私人练习30分钟后失效，不保存到课程数据库。', lang)}</p>
      {state.catalogue?.study?.enabled && state.catalogue.study.information ? (
        <p class="sm-muted"><a href={state.catalogue.study.information} target="_blank" rel="noopener">{t('About this study', '关于本研究', lang)}</a></p>
      ) : null}
      <Error message={state.error} />
      {state.view === 'session' && session ? (
        <Session key={session.session} session={session} cond={cond} busy={state.busy} lang={lang}
                 onAttempt={(answer) => update(client.attempt(session.session, answer))}
                 onHint={() => update(client.hint(session.session))}
                 onExplain={() => update(client.explain(session.session))}
                 onBack={() => { client.forget(session.session).catch(() => {}); dispatch({ type: 'closed' }); }}
                 onNavigate={navigate} />
      ) : (
        <Catalogue catalogue={state.catalogue} lang={lang} onStart={(concept, task) => { if (!state.busy) update(client.start(concept, task)); }} />
      )}
      {state.busy ? <p class="sm-muted sm-busy">{t('Working…', '处理中…', lang)}</p> : null}
    </div>
  );
}
