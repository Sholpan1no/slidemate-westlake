import { postJSON } from '../lib/api.js';

/** The reviewed-bank practice API (/api/learning) as plain functions; classroom headers are optional. */
export function createLearningClient({ language = 'en', headers = () => ({}), scope = {}, fetchImpl } = {}) {
  const endpoint = scope.course && scope.lecture ? '/api/lecture-practice' : '/api/learning';
  const call = (action, data = {}) => postJSON(endpoint, { action, language, ...scope, ...data }, { headers: headers() || {}, fetchImpl });
  return {
    catalogue: () => call('catalogue'),
    start: (concept, task) => call('start', { concept, task }),
    attempt: (session, answer) => call('attempt', { session, answer }),
    hint: (session) => call('hint', { session }),
    explain: (session) => call('explain', { session }),
    forget: (session) => call('forget', { session }),
  };
}
