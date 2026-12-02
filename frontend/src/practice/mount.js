import { h, render } from 'preact';
import { language } from '../lib/i18n.js';
import { createLearningClient } from './api.js';
import { Panel } from './Panel.jsx';

/** Mount the practice panel into a lecture page: a launcher button plus a side panel. */
export function mountPractice({ root = document.body, win = window } = {}) {
  if (win.studyContext?.preview) return null;                       // instructor preview: no practice
  if (['teacher', 'project'].includes(win.PPTClassroom?.role)) return null;
  const lang = language();
  const scope = win.studyContext ? { course: win.studyContext.course, lecture: win.studyContext.lecture } : {};
  const client = createLearningClient({ language: lang, headers: () => win.PPTClassroom?.headers?.() ?? {}, scope });
  // Evidence cites original pages; routePages maps them to deck positions when AI additions are inserted.
  const navigate = (page) => {
    const target = page || 1;
    const route = win.studyContext?.routePages;
    const index = Array.isArray(route) && route.includes(target) ? route.indexOf(target) : target - 1;
    win.PPTDeck?.navigate?.(Math.max(0, index));
  };

  const launcher = document.createElement('button');
  launcher.type = 'button';
  launcher.className = 'sm-practice-launcher';
  launcher.textContent = lang === 'zh' ? '练习' : 'Practice';
  launcher.setAttribute('aria-expanded', 'false');
  const host = document.createElement('aside');
  host.className = 'sm-practice-host';
  host.setAttribute('aria-label', lang === 'zh' ? '概念练习' : 'Guided practice');
  host.hidden = true;
  root.append(launcher, host);

  const api = {
    open() { host.hidden = false; launcher.setAttribute('aria-expanded', 'true'); render(h(Panel, { client, lang, navigate, onClose: api.close }), host); host.querySelector('.sm-close')?.focus(); },
    close() { host.hidden = true; launcher.setAttribute('aria-expanded', 'false'); launcher.focus(); },
    toggle() { host.hidden ? api.open() : api.close(); },
  };
  launcher.addEventListener('click', api.toggle);
  win.SlideMatePracticePanel = api;
  return api;
}
