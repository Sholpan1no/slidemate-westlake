"""Authenticated HTTP boundary for the existing lecture reader and instructor review."""
import json
import threading

from slidemate.app.classroom.state import ClassroomError
from slidemate.app.llm import university
from slidemate.app.practice.adapters import provider_for_current_request, translate_errors
from slidemate.app.practice.lecture import LecturePractice
from slidemate.app.teaching import TeachingError

STORE = None
LOCK = threading.Lock()
MODEL_ACTIONS = ('curate', 'draft', 'attempt', 'hint', 'explain', 'give_up')


def store(accounts, teaching):
    global STORE
    with LOCK:
        if STORE is None or STORE.accounts is not accounts:
            STORE = LecturePractice(accounts, teaching)
    return STORE


def post(handler, route, origin, expected_origin, accounts, teaching, limits):
    if route != '/api/lecture-practice':
        return False
    connection = binding = None
    held = False
    try:
        account = accounts.account(handler.workspace_token())
        if not account:
            raise ClassroomError(403, 'Sign in to practice this lecture.')
        if origin != expected_origin or handler.headers.get('Sec-Fetch-Site') == 'cross-site':
            raise ClassroomError(403, 'Same-origin request required.')
        if handler.headers.get('Content-Type', '').split(';')[0] != 'application/json':
            raise ClassroomError(400, 'Send JSON.')
        length = int(handler.headers.get('Content-Length', '0'))
        if not 0 < length <= 524288:
            raise ClassroomError(413, 'Practice request is empty or exceeds 512 KiB.')
        handler.connection.settimeout(120)
        data = json.loads(handler.rfile.read(length))
        if not isinstance(data, dict):
            raise ClassroomError(400, 'Send a JSON object.')
        service = store(accounts, teaching)
        # Check visibility/ownership before opening a model connection or spending model budget.
        with translate_errors():
            service.context(account, data.get('course'), data.get('lecture'), data.get('language', 'en'))
        action = data.get('action')
        if action in ('curate', 'draft', 'save', 'publish', 'review') and not account['is_teacher']:
            raise ClassroomError(403, 'Only the course instructor can edit practice.')
        if action in ('curate', 'draft') and data.get('allowSourceTransfer') is not True:
            raise ClassroomError(400, 'Confirm sending this lecture to the configured AI provider.')
        provider = None
        if action in MODEL_ACTIONS:
            limited = limits.acquire('lecture-practice:' + account['id'])
            if limited:
                raise ClassroomError(429, limited)
            held = True
            if university.enabled(handler.server):
                handler.student_access()
                session = university.SESSIONS.get(handler.student_sid())
                if session.owner != account['id']:
                    raise ClassroomError(401, 'Reconnect the lecture AI assistant from this account.')
                connection = university.SESSIONS.acquire(handler.student_sid())
                binding = university.CURRENT.set(connection)
            provider = provider_for_current_request()
        with translate_errors():
            result = service.action(account, data, provider)
        failure = None
    except (ClassroomError, TeachingError) as exc:
        failure = (exc.code, {'error': exc.message})
    except university.AccessError as exc:
        failure = (exc.status, {'error': exc.message, 'code': exc.code})
    except (ValueError, TypeError):
        failure = (400, {'error': 'Invalid practice request. Reload and retry.'})
    except Exception:
        failure = (502, {'error': 'Practice generation failed. Your published bank and last successful attempt are preserved.'})
    finally:
        if binding is not None:
            university.CURRENT.reset(binding)
        if connection is not None:
            university.SESSIONS.release(connection)
        if held:
            limits.release()
    if failure:
        handler.json_response(*failure)
    else:
        handler.json_response(200, result)
    return True
