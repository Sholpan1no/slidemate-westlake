/** Per-slide study events for logged-in course readers (module form of the former assets/study-events.js). */
const node = document.getElementById('studyContext');
if (node) {
  window.studyContext = JSON.parse(node.textContent);
  const context = window.studyContext;
  let last = -1;
  const note = document.createElement('p');
  note.className = 'student-shared-note';
  note.style.cssText = 'padding:8px 20px;color:var(--ink,#1f3a33);background:var(--surface,#fff)';
  document.querySelector('.source-footer')?.before(note);
  function update() {
    // With AI additions inserted, routePages maps each deck position to its original page (null for an addition).
    const routeIndex = window.PPTDeck?.current() || 0;
    const slide = context.routePages ? context.routePages[routeIndex] : routeIndex + 1;
    if (last === routeIndex) return;
    last = routeIndex;
    window.studyContext.slide = slide;
    if (!slide) { note.hidden = true; return; }
    note.textContent = context.notes[slide] || '';
    note.hidden = !note.textContent;
    if (context.preview) { parent.postMessage({ type: 'xiaoxi-slide', slide }, location.origin); return; }
    fetch('/api/study/open', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...context, notes: undefined, slide }) }).catch(() => {});
  }
  const deck = document.getElementById('deck');
  if (deck) new MutationObserver(update).observe(deck, { attributes: true, subtree: true, attributeFilter: ['class'] });
  update();
  if (context.preview) {
    document.querySelectorAll('[data-editable]').forEach((n) => n.removeAttribute('contenteditable'));
    document.addEventListener('keydown', (e) => { if (['e', 'n'].includes(e.key.toLowerCase())) e.stopImmediatePropagation(); }, true);
  }
}
