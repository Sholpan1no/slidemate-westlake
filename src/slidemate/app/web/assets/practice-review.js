/** Instructor review in the existing lecture workspace; no model output becomes HTML. */
export function mountPracticeReview(parent, { course, lecture, language = 'en' }) {
  const L = (en, zh) => language === 'zh' ? zh : en;
  const kindName = kind => ({explain:L('Explanation question','解释题'),apply:L('Application question','应用题'),diagnose:L('Error-diagnosis question','错误诊断题')})[kind] || kind;
  const make = (tag, text) => { const n = document.createElement(tag); if (text) n.textContent = text; return n; };
  const section = make('section'); section.className = 'practice-review teaching-panel'; section.id = 'guided-practice';
  section.append(make('h2', L('Guided practice', '引导练习')),
    make('p', L('Extract the lecture concepts, draft questions for each selected concept, and save your edits. Review and publish when ready. Drafts stay private until you publish.',
      '先提取讲义概念，再为选定概念起草问题并保存修改。准备好后审核并发布；发布前草稿仅教师可见。')));
  const status = make('p'); status.setAttribute('role', 'status'); section.append(status);
  const consentLabel = make('label'), consent = make('input'); consent.type = 'checkbox';
  consentLabel.append(consent, make('span', L('Send the lecture text and notes to the configured AI provider for drafting.', '将讲义原文和批注发送给已配置的 AI 服务商以起草练习。')));
  section.append(consentLabel);
  const controls = make('div'); controls.className = 'teaching-actions'; section.append(controls);
  const editor = make('div'); section.append(editor);
  const reviewedLabel = make('label'), reviewed = make('input'); reviewed.type = 'checkbox';
  reviewedLabel.append(reviewed, make('span', L('I reviewed the included questions, source evidence, private criteria, misconceptions and worked answers.',
    '我已审核选中的问题、来源依据、内部标准、误解和完整答案。')));
  section.append(reviewedLabel);
  const publishControls = make('div'); publishControls.className = 'teaching-actions'; section.append(publishControls); parent.append(section);
  let state = null, busy = false, dirty = false;
  const changed = () => { dirty = true; reviewed.checked = false; };
  async function call(action, data = {}) {
    const response = await fetch('/api/lecture-practice', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action, course, lecture, language, version: state?.version, allowSourceTransfer: consent.checked, ...data }),
      signal: AbortSignal.timeout(300000) });
    const value = await response.json();
    if (!response.ok) throw Error(value.error || `HTTP ${response.status}`);
    return value;
  }
  function button(parent, text, fn) {
    const b = make('button', text); b.type = 'button'; parent.append(b);
    b.onclick = async () => {
      if (busy) return;
      busy = true; section.setAttribute('aria-busy', 'true');
      const disabled = [...section.querySelectorAll('button,input,textarea,select')].map(n => [n, n.disabled]);
      disabled.forEach(([n]) => { n.disabled = true; });
      status.textContent = L('Preparing practice… Keep this page open.', '正在准备练习… 请保持页面打开。');
      try { await fn(); } catch (e) { status.textContent = e.message; }
      finally { busy = false; section.setAttribute('aria-busy', 'false'); disabled.forEach(([n, value]) => { n.disabled = value; }); }
    };
    return b;
  }
  function field(parent, label, value, change, rows = 2) {
    const wrap = make('label', label); wrap.className = 'teaching-field';
    const input = make('textarea'); input.rows = rows; input.value = value || '';
    input.oninput = () => { changed(); change(input.value); }; wrap.append(input); parent.append(wrap);
  }
  function evidence(parent, spans) {
    for (const span of spans || []) {
      const label = make('label', L('Evidence slide', '依据页码')), page = make('input'); page.type = 'number'; page.min = '1'; page.value = span.page;
      page.oninput = () => { changed(); span.page = Number(page.value); }; label.append(page); parent.append(label);
      field(parent, L('Exact source quotation', '来源原文'), span.quote, v => { span.quote = v; });
    }
  }
  function draw() {
    editor.replaceChildren();
    for (const concept of state?.draft?.catalog?.concepts || []) {
      const details = make('details'); details.open = true; details.append(make('summary', concept.title));
      field(details, L('Concept title', '概念名称'), concept.title, v => { concept.title = v; }, 1);
      field(details, L('Definition', '定义'), concept.definition, v => { concept.definition = v; });
      field(details, L('Learning objective', '学习目标'), concept.objective, v => { concept.objective = v; });
      evidence(details, concept.evidence);
      button(details, L('Draft questions for this concept', '为此概念起草问题'), async () => {
        if (!consent.checked) throw Error(L('Confirm sending the lecture to the AI provider first.', '请先确认将讲义发送给 AI 服务商。'));
        await load(await call('draft', { concept: concept.id, draft: state.draft }));
      });
      for (const item of state.draft.items.filter(i => i.concept_id === concept.id)) {
        const task = item.task;
        if (!task) { details.append(make('p', item.error || L('Draft failed. Try drafting again.', '起草失败，请重试。'))); continue; }
        const entry = make('details'); entry.className = 'practice-task';
        entry.open = item.status === 'flagged' || item.status === 'edited';
        entry.append(make('summary', kindName(task.kind) + (item.status === 'edited' ? L(' · Edited draft', ' · 已修改草稿') : '')));
        const group = make('fieldset'); group.append(make('legend', kindName(task.kind)));
        const includeLabel = make('label'), include = make('input'); include.type = 'checkbox'; include.checked = item.included;
        include.onchange = () => { changed(); item.included = include.checked; };
        includeLabel.append(include, make('span', L('Include this question', '选用此问题'))); group.append(includeLabel);
        if (item.status === 'flagged') group.append(make('p', L('Critic flagged this draft: ', '审核代理标记了此草稿：') + task.critique));
        if (item.status === 'edited') group.append(make('p', L('Edited after generation; instructor review pending. Earlier Critic verdicts apply to the previous version.',
          '生成后已修改，待教师审核。此前审核代理的结论仅适用于修改前的版本。')));
        field(group, L('Question', '问题'), task.question, v => { task.question = v; });
        if (task.kind === 'diagnose') field(group, L('Student solution to diagnose', '待诊断的学生解答'), task.stimulus, v => { task.stimulus = v; });
        for (const criterion of task.rubric) {
          field(group, L('Feedback label (no solution)', '反馈维度（不含答案）'), criterion.label, v => { criterion.label = v; }, 1);
          field(group, L('Private correctness criterion', '内部评分标准'), criterion.expected, v => { criterion.expected = v; });
        }
        for (const misconception of task.anticipated_misconceptions) field(group, L('Anticipated misconception', '预期误解'), misconception.statement, v => { misconception.statement = v; });
        evidence(group, task.evidence);
        field(group, L('Private worked answer', '内部完整答案'), task.reference_answer, v => { task.reference_answer = v; }, 4);
        entry.append(group); details.append(entry);
      }
      editor.append(details);
    }
  }
  async function load(value) {
    state = value; dirty = false; reviewed.checked = false; draw();
    status.textContent = state.stale ? L('The lecture changed. Extract its concepts again; old questions are not served.', '讲义已变化，请重新提取概念；旧问题不会提供给学生。')
      : state.hasPublished ? L('Reviewed practice is published. New draft edits stay private until published.', '已发布审核后的练习。新的草稿修改在发布前保持私有。')
        : L('Draft only. Review and publish questions to make them available to students.', '当前为草稿，请审核并发布问题后供学生使用。');
  }
  button(controls, L('Extract lecture concepts', '提取讲义概念'), async () => {
    if (!consent.checked) throw Error(L('Confirm sending the lecture to the AI provider first.', '请先确认将讲义发送给 AI 服务商。'));
    if (state?.draft && !confirm(L('Replace this private draft? Published questions remain available until you publish a replacement.', '替换当前私有草稿？已发布的问题会保留，直到你发布替代版本。'))) return;
    await load(await call('curate'));
  });
  button(controls, L('Reload saved review', '重新载入审核内容'), async () => {
    if (dirty && !confirm(L('Discard the unsaved review edits?', '放弃未保存的审核修改？'))) return;
    await load(await call('review'));
  });
  button(publishControls, L('Save draft', '保存草稿'), async () => {
    if (!state?.draft) throw Error(L('Extract lecture concepts before saving a draft.', '请先提取讲义概念，再保存草稿。'));
    status.textContent = L('Saving draft…', '正在保存草稿…');
    await load(await call('save', { draft: state.draft }));
    status.textContent = L('Draft saved. Instructor review is still pending.', '草稿已保存，仍待教师审核。');
  });
  button(publishControls, L('Publish reviewed questions', '发布已审核问题'), async () => {
    if (!reviewed.checked) throw Error(L('Confirm your review before publishing.', '请先确认已完成审核。'));
    await load(await call('publish', { draft: state.draft, reviewed: true }));
  });
  call('review').then(load).catch(e => { status.textContent = e.message; });
}
