"""Lecture augmentation HTTP boundary. Reuses account, SQLite and university transport."""
import json
import threading
from urllib.parse import parse_qsl, urlsplit

from slidemate.app.slides.store import LectureAugmentations
from slidemate.app.slides.render import preview_document
from slidemate.app.slides import sources
from slidemate.app.teaching import TeachingError
from slidemate.app.llm import university, client
from slidemate.app.config import api_key,settings

STORE=None
LOCK=threading.Lock()


def store(accounts,teaching):
    global STORE
    with LOCK:
        if STORE is None or STORE.accounts is not accounts:STORE=LectureAugmentations(accounts,teaching)
    return STORE


def get(handler,route,head,accounts,teaching,base,deck_name):
    retired=route in ('/slides','/slides.html') or route.startswith('/api/slides/')
    if retired:
        handler.json_response(410,{'error':'Slide Studio has been retired. Open an existing lecture to add an explanation in context.'},head)
        return True
    if route not in ('/api/lecture-augmentation','/api/lecture-augmentation/preview'):return False
    account=accounts.account(handler.workspace_token())
    if not account:handler.json_response(403,{'error':'Sign in to augment this lecture.'},head);return True
    try:
        params=dict(parse_qsl(urlsplit(handler.path).query))
        state=store(accounts,teaching).read(account,params.get('course'),params.get('lecture'))
        if route.endswith('/preview'):
            if state['stale']:sources.fail('The source lecture changed. The saved proposal is preserved but needs review.',409)
            proposal=state['proposal']
            if not proposal:sources.fail('No pending explanatory slide.',404)
            raw=preview_document(proposal,[s['id'] for s in state['originals']],(base/deck_name).read_text()).encode()
            handler.send_response(200);handler.send_header('Content-Type','text/html; charset=utf-8');handler.send_header('Content-Length',str(len(raw)));handler.send_header('Cache-Control','no-store');handler.end_headers()
            if not head:handler.wfile.write(raw)
        else:handler.json_response(200,state,head)
    except TeachingError as exc:handler.json_response(exc.code,{'error':exc.message},head)
    except (ValueError,TypeError):handler.json_response(400,{'error':'Invalid lecture request.'},head)
    return True


def post(handler,route,origin,expected_origin,accounts,teaching,limits):
    if route.startswith('/api/slides/'):
        handler.json_response(410,{'error':'Open the existing lecture viewer to generate one explanatory addition.'});return True
    if route!='/api/lecture-augmentation':return False
    held=False;connection=None;result=None;failure=None
    try:
        account=accounts.account(handler.workspace_token())
        if not account:sources.fail('Sign in to augment this lecture.',403)
        if origin!=expected_origin or handler.headers.get('Sec-Fetch-Site')=='cross-site':sources.fail('Same-origin request required.',403)
        length=int(handler.headers.get('Content-Length','0'))
        if not 0<length<=65536:sources.fail('Request is empty or exceeds 64 KiB.',413)
        if handler.headers.get('Content-Type','').split(';')[0]!='application/json':sources.fail('Send JSON.',400)
        handler.connection.settimeout(120)
        data=json.loads(handler.rfile.read(length))
        if not isinstance(data,dict):sources.fail('Send a JSON object.',400)
        service=store(accounts,teaching)
        # Recheck authoritative lecture visibility and ownership before any model use.
        state=service.read(account,data.get('course'),data.get('lecture'))
        if type(data.get('version')) is not int or data['version']!=state['version']:sources.fail('The additions changed. Reload before trying again.',409)
        if state['stale']:sources.fail('The original lecture changed; saved additions remain preserved.',409)
        if data.get('action') in ('generate','regenerate'):
            if data.get('allowSourceTransfer') is not True:sources.fail('Confirm sending original lecture text/notes to the existing AI connection.',400)
            limited=limits.acquire('augmentation:'+account['id'])
            if limited:sources.fail(limited,429)
            held=True
            if university.enabled(handler.server):
                handler.student_access()
                session=university.SESSIONS.get(handler.student_sid())
                if session.owner!=account['id']:sources.fail('Reconnect the lecture AI assistant from this account.',401)
                connection=university.SESSIONS.acquire(handler.student_sid())
                def generate(instructions,payload):
                    return university.infer(connection,{'instructions':instructions,'input':[{'role':'user','content':[{'type':'input_text','text':json.dumps(payload,ensure_ascii=False)}]}]})
            else:
                if not api_key():sources.fail('The existing lecture AI provider is not configured. Configure the lecture assistant before generating.',401)
                def generate(instructions,payload):
                    config=settings()
                    body={'model':config.model,'instructions':instructions,'input':[{'role':'user','content':[{'type':'input_text','text':json.dumps(payload,ensure_ascii=False)}]}],
                          'max_output_tokens':config.max_output_tokens,'stream':False,'store':False}
                    return client.call_openai({},body)

        else:
            # The body and version cap bound writes; no model budget is spent.
            generate=None
        result=service.action(account,data,generate)
    except TeachingError as exc:failure=(exc.code,{'error':exc.message})
    except university.AccessError as exc:failure=(exc.status,{'error':exc.message,'code':exc.code})
    except (ValueError,TypeError):failure=(400,{'error':'Invalid augmentation request. Saved additions are unchanged.'})
    except (BrokenPipeError,ConnectionResetError):return True
    except Exception:failure=(502,{'error':'Generation or saving failed. No original slide was changed; retry explicitly.'})
    finally:
        if connection is not None:university.SESSIONS.release(connection)
        if held:limits.release()
    if failure:handler.json_response(*failure)
    else:handler.json_response(200,result)
    return True
