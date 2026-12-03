import { h, render } from 'preact';
import { createLearningClient } from './api.js';
import { Panel } from './Panel.jsx';

export function mountPractice({ root = document.body, win = window } = {}) {
  if (win.studyContext?.preview || ['teacher', 'project'].includes(win.PPTClassroom?.role)) return null;
  const lang = 'en';
  const scope = win.studyContext ? { course: win.studyContext.course, lecture: win.studyContext.lecture } : {};
  const client = createLearningClient({ language: lang, headers: () => win.PPTClassroom?.headers?.() ?? {}, scope });
  const route = win.studyContext?.routePages;
  const lecture = JSON.parse(root.querySelector('#sourceLectureData')?.textContent || '{}');
  const navigate = page => {
    const index = route?.includes(page) ? route.indexOf(page) : (page || 1) - 1;
    win.PPTDeck?.navigate?.(index);
  };

  const launcher = document.createElement('button');
  launcher.type = 'button';
  launcher.className = 'sm-practice-launcher';
  launcher.textContent = 'Guided practice';
  launcher.setAttribute('aria-controls', 'guidedPracticePanel');
  launcher.setAttribute('aria-expanded', 'false');
  const host = document.createElement('dialog');
  host.className = 'sm-practice-host';
  host.id = 'guidedPracticePanel';
  host.setAttribute('aria-labelledby', 'practiceTitle');
  (root.querySelector('.source-header-tools') || root).append(launcher);
  root.append(host);
  host.addEventListener('keydown', event => event.stopPropagation());
  host.addEventListener('touchend', event => event.stopPropagation());

  const api = {
    open() {
      if (host.open) return;
      launcher.setAttribute('aria-expanded', 'true');
      render(h(Panel, { client, lang, lecture, route, navigate, onClose: api.close }), host);
      host.showModal();
    },
    close() {
      host.close();
      launcher.setAttribute('aria-expanded', 'false');
      launcher.focus();
    },
    toggle() { host.open ? api.close() : api.open(); },
  };
  host.addEventListener('cancel', event => {
    event.preventDefault();
    api.close();
  });
  launcher.addEventListener('click', api.toggle);
  win.SlideMatePracticePanel = api;
  if (win.location.hash === '#practice') api.open();
  return api;
}
