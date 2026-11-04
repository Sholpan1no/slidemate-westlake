/** UI language: the legacy PPTI18n switch when present, else the document language. */
export function language() {
  const legacy = globalThis.window?.PPTI18n?.language;
  if (legacy === 'zh' || legacy === 'en') return legacy;
  const lang = globalThis.document?.documentElement?.lang || 'en';
  return lang.toLowerCase().startsWith('zh') ? 'zh' : 'en';
}

export function t(en, zh, lang = language()) {
  return lang === 'zh' ? zh : en;
}
