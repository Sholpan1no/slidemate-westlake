"""In-context augmentation: real sources and persistence, explicit model fixtures."""
from copy import deepcopy
import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock,patch

from slidemate.app.auth import Accounts
from slidemate.app.teaching import Teaching,TeachingError
from slidemate.app.courses import render_lecture
from slidemate.app.slides.store import LectureAugmentations,sequence
from slidemate.app.slides.pipeline import AugmentationPipeline,validate_addition
from slidemate.app.slides.render import render_addition
from slidemate.app.slides.sources import from_course

ROOT=Path(__file__).resolve().parents[2]


def fixture_slide(source,page=6):
    p=source['pages'][page-1];quote=next(l for l in p['text'].splitlines() if len(l)>8)
    return {'title':'Projection explained','kind':'concept','bullets':[{'text':quote,'evidence':{'page':page,'quote':quote}}],
            'notes':'A source-grounded explanation.','formula':None,'diagram':None,'prompt':''}


class AugmentationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.accounts=Accounts(Path(self.tmp.name)/'accounts.sqlite3');self.accounts.seed('SyntheticStudent123!','SyntheticTeacher123!')
        self.teaching=Teaching(self.accounts,ROOT/'src/slidemate/app/web');self.teaching.seed()
        self.store=LectureAugmentations(self.accounts,self.teaching)
        self.student={'id':'DEMO2026','is_teacher':False};self.teacher={'id':'202400000','is_teacher':True}
        self.course='linear-algebra';self.lecture='vectors'
        self.state=self.store.read(self.student,self.course,self.lecture)
        self.source=from_course(self.teaching,self.student,self.course,self.lecture)
        self.original=deepcopy(self.teaching.lecture(self.course,self.lecture)[1])
        self.slide=fixture_slide(self.source)

    def data(self,state=None,**extra):
        return {'course':self.course,'lecture':self.lecture,'version':(state or self.state)['version'],**extra}

    def generated(self,state=None,**extra):
        model=Mock(side_effect=[({'slides':[self.slide]},'fixture-model'),({'issues':[]},'fixture-model')])
        result=self.store.action(self.student,self.data(state,action='generate',sourceSlideId='vectors-6',anchorId='vectors-6',position='after',instruction='Explain this projection.',allowSourceTransfer=True,objective='Understand retained and removed directions.',**extra),model)
        return result,model

    def inserted(self,state=None):
        pending,model=self.generated(state)
        return self.store.action(self.student,self.data(pending,action='insert',proposalId=pending['proposal']['id'],confirmed=True))

    def test_exactly_one_and_full_context_including_neighbours(self):
        pending,model=self.generated()
        self.assertEqual(pending['additions'],[])
        context=model.call_args_list[0].args[1]
        self.assertEqual(context['outputSlides'],1)
        self.assertEqual(context['selectedSlide']['id'],'vectors-6')
        self.assertGreater(len(context['surroundingSlides']),1)
        self.assertEqual(len(context['source']['pages']),7)
        self.assertIn('retained',context['learningObjective'])
        self.assertEqual(pending['proposal']['trace'],['generate','verify'])

    def test_more_than_one_is_rejected_without_saving(self):
        model=Mock(return_value=({'slides':[self.slide,self.slide]},'fixture'))
        with self.assertRaises(TeachingError):AugmentationPipeline(model).run(self.source,{})
        self.assertEqual(self.store.read(self.student,self.course,self.lecture)['version'],0)

    def test_invalid_quotes_formula_and_diagram_are_rejected(self):
        for change in [{'bullets':[{'text':'Invented','evidence':{'page':6,'quote':'Fabricated original lecture quote'}}]}, {'formula':'not an object'}, {'diagram':'not an object'}]:
            with self.assertRaises(TeachingError):validate_addition(dict(self.slide,**change),self.source)

    def test_independent_review_repair_and_failure_preserves_source(self):
        model=Mock(side_effect=[({'slides':[self.slide]},'fixture'),({'issues':['Incorrect derivation.']},'fixture'),({'slides':[self.slide]},'fixture'),({'issues':[]},'fixture')])
        result=AugmentationPipeline(model).run(self.source,{})
        self.assertEqual(result['trace'],['generate','verify','adjust','verify'])
        model=Mock(side_effect=[({'slides':[self.slide]},'fixture'),({'issues':['Still unsupported']},'fixture'),({'slides':[self.slide]},'fixture'),({'issues':['Still unsupported']},'fixture')])
        with self.assertRaises(TeachingError):AugmentationPipeline(model).run(self.source,{})
        self.assertEqual(self.original,self.teaching.lecture(self.course,self.lecture)[1])

    def test_preview_and_confirmation_before_insertion(self):
        p,_=self.generated()
        with self.assertRaises(TeachingError):self.store.action(self.student,self.data(p,action='insert',proposalId=p['proposal']['id']))
        state=self.store.action(self.student,self.data(p,action='insert',proposalId=p['proposal']['id'],confirmed=True))
        self.assertEqual(len(state['additions']),1)
        ids=[o['id'] for o in state['originals']];route=sequence(ids,state['additions'])
        self.assertEqual(route[5:8],['vectors-6',state['additions'][0]['id'],'vectors-7'])
        self.assertEqual([i for i in route if i in ids],ids)
        self.assertEqual(self.original,self.teaching.lecture(self.course,self.lecture)[1])

    def test_original_html_ids_and_content_unchanged(self):
        state=self.inserted();template=(ROOT/'src/slidemate/app/web/deck.html').read_text()
        course,lecture=self.teaching.lecture(self.course,self.lecture)
        baseline=render_lecture(template,course,lecture)
        composed=render_lecture(template,course,lecture,state)
        import re
        # The generated source uses one complete top-level section for each original.
        for original in state['originals']:
            pattern=r'<section class="slide course-slide" data-id="'+re.escape(original['id'])+r'".*?</section>'
            self.assertEqual(re.search(pattern,baseline,re.S).group(),re.search(pattern,composed,re.S).group())
        self.assertEqual(composed.count('data-augmentation="true"'),1)

    def test_manual_edit_reopen_and_model_status(self):
        state=self.inserted();a=state['additions'][0];changed=dict(a['slide'],title='Edited projection',notes='Saved notes')
        state=self.store.action(self.student,self.data(state,action='edit',additionId=a['id'],slide=changed))
        reopened=LectureAugmentations(self.accounts,self.teaching).read(self.student,self.course,self.lecture)
        self.assertEqual(reopened['additions'][0]['slide']['title'],'Edited projection')
        self.assertEqual(reopened['additions'][0]['position'],'after')
        self.assertFalse(reopened['additions'][0]['verification']['modelReviewed'])

    def test_regeneration_preserves_identity_position_until_confirmed(self):
        state=self.inserted();a=deepcopy(state['additions'][0]);slide=dict(a['slide'],title='Regenerated projection')
        model=Mock(side_effect=[({'slides':[slide]},'fixture'),({'issues':[]},'fixture')])
        p=self.store.action(self.student,self.data(state,action='regenerate',additionId=a['id'],instruction='Simplify',allowSourceTransfer=True),model)
        self.assertEqual(p['additions'][0],a)
        applied=self.store.action(self.student,self.data(p,action='insert',proposalId=p['proposal']['id'],confirmed=True))
        self.assertEqual(applied['additions'][0]['id'],a['id']);self.assertEqual(applied['additions'][0]['anchorId'],a['anchorId'])
        self.assertEqual(applied['additions'][0]['slide']['title'],'Regenerated projection')

    def test_delete_undo_redo_and_reopen(self):
        state=self.inserted();identity=state['additions'][0]['id']
        state=self.store.action(self.student,self.data(state,action='delete',additionId=identity));self.assertEqual(state['additions'],[])
        state=self.store.action(self.student,self.data(state,action='undo'));self.assertEqual(state['additions'][0]['id'],identity)
        state=self.store.action(self.student,self.data(state,action='redo'));self.assertEqual(state['additions'],[])
        reopened=self.store.read(self.student,self.course,self.lecture);self.assertTrue(reopened['past'])
        state=self.store.action(self.student,self.data(reopened,action='undo'));self.assertEqual(state['additions'][0]['id'],identity)

    def test_move_before_between_and_reorder_siblings(self):
        first=self.inserted();second=self.inserted(first);a,b=second['additions']
        moved=self.store.action(self.student,self.data(second,action='move',additionId=b['id'],anchorId='vectors-6',position='after',relativeTo=a['id'],relation='before'))
        route=sequence([o['id'] for o in moved['originals']],moved['additions']);self.assertEqual(route[6:8],[b['id'],a['id']])
        moved=self.store.action(self.student,self.data(moved,action='move',additionId=b['id'],anchorId='vectors-1',position='before'))
        self.assertEqual(sequence([o['id'] for o in moved['originals']],moved['additions'])[0],b['id'])

    def test_account_isolation_authorization_and_stale_version(self):
        state=self.inserted();other=self.store.read(self.teacher,self.course,self.lecture);self.assertEqual(other['additions'],[])
        with self.assertRaises(TeachingError):self.store.action(self.teacher,self.data(other,action='delete',additionId=state['additions'][0]['id']))
        with self.assertRaises(TeachingError):self.store.action(self.student,self.data(action='undo'))
        with self.accounts.connect() as db:db.execute("UPDATE teaching_lectures SET status='draft' WHERE course=? AND id=?",(self.course,self.lecture))
        with self.assertRaises(TeachingError):self.store.read(self.student,self.course,self.lecture)
        self.assertFalse(self.store.read(self.teacher,self.course,self.lecture)['additions'])

    def test_source_revision_change_preserves_saved_data_but_blocks_mutations(self):
        state=self.inserted()
        with self.accounts.connect() as db:
            row=db.execute('SELECT data FROM teaching_lectures WHERE course=? AND id=?',(self.course,self.lecture)).fetchone();item=json.loads(row[0]);item['slides'][0]['lead']='Changed original lecture text.'
            db.execute('UPDATE teaching_lectures SET data=? WHERE course=? AND id=?',(json.dumps(item),self.course,self.lecture))
        reopened=self.store.read(self.student,self.course,self.lecture);self.assertTrue(reopened['stale']);self.assertEqual(reopened['additions'],state['additions'])
        with self.assertRaises(TeachingError):self.store.action(self.student,self.data(reopened,action='undo'))

    def test_escape_generated_content(self):
        state=self.inserted();a=state['additions'][0];a['slide']['title']='<img src=x onerror=alert(1)>'
        html=render_addition(a,[o['id'] for o in state['originals']]);self.assertIn('&lt;img',html);self.assertNotIn('<img src=x',html)

class AugmentationHTTPTests(unittest.TestCase):
    """Real HTTP boundary; mock only configured provider transport."""
    def setUp(self):
        from contextlib import ExitStack
        from slidemate.app.server import app,generation
        self.app,self.generation=app,generation
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.accounts=Accounts(Path(self.tmp.name)/'accounts.sqlite3');self.accounts.seed('SyntheticStudent123!','SyntheticTeacher123!')
        self.teaching=Teaching(self.accounts,app.BASE_DIR);self.teaching.seed()
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        for name,value in [('ACCOUNTS',self.accounts),('TEACHING',self.teaching),('REQUEST_LIMITS',app.RequestLimits(100,1000,2))]:self.stack.enter_context(patch.object(app,name,value))
        self.mode=self.stack.enter_context(patch.object(app.university,'enabled',return_value=False))
        self.stack.enter_context(patch.object(generation,'api_key',return_value='SYNTHETIC_SERVER_KEY'))
        self.source=from_course(self.teaching,{'id':'DEMO2026','is_teacher':False},'linear-algebra','vectors')
        self.calls=[]
        def provider(headers,body):
            self.calls.append(body)
            return ({'issues':[]} if 'Review the candidate' in body['instructions'] else {'slides':[fixture_slide(self.source)]}),'synthetic-model'
        self.provider=self.stack.enter_context(patch.object(generation.client,'call_openai',side_effect=provider))
        self.http=app.ThreadingHTTPServer(('127.0.0.1',0),app.PresentationHandler)
        self.thread=threading.Thread(target=self.http.serve_forever,daemon=True);self.thread.start();self.addCleanup(self.stop)
        self.origin='http://127.0.0.1:'+str(self.http.server_port)
        self.cookie='workspace_session='+self.accounts.login('DEMO2026','SyntheticStudent123!','fixture')[0]
        self.data={'course':'linear-algebra','lecture':'vectors','version':0,'action':'generate','sourceSlideId':'vectors-6','anchorId':'vectors-6','position':'after','instruction':'Explain the projection.','allowSourceTransfer':True}

    def stop(self):
        self.http.shutdown();self.http.server_close();self.thread.join()

    def request(self,path='/api/lecture-augmentation',data=None,cookie=None,origin=None,extra=None):
        c=http.client.HTTPConnection('127.0.0.1',self.http.server_port)
        headers={'Cookie':self.cookie if cookie is None else cookie,'Origin':origin or self.origin,'Content-Type':'application/json',**(extra or {})}
        c.request('POST' if data is not None else 'GET',path,json.dumps(data) if data is not None else None,headers)
        r=c.getresponse();body=r.read();status=r.status;c.close();return status,body

    def test_operator_one_preview_confirmation_and_private_reopen(self):
        code,raw=self.request(data=self.data);self.assertEqual(code,200);p=json.loads(raw)
        self.assertEqual(p['additions'],[]);self.assertEqual(len(self.calls),2)
        self.assertFalse(self.calls[0]['store']);self.assertFalse(self.calls[0]['stream']);self.assertNotIn('SYNTHETIC_SERVER_KEY',raw.decode())
        query='?course=linear-algebra&lecture=vectors'
        code,html=self.request('/api/lecture-augmentation/preview'+query);self.assertEqual(code,200);self.assertEqual(html.count(b'data-augmentation="true"'),1)
        code,_=self.request(data=dict(self.data,action='insert',version=p['version'],proposalId=p['proposal']['id']));self.assertEqual(code,400)
        code,raw=self.request(data=dict(self.data,action='insert',version=p['version'],proposalId=p['proposal']['id'],confirmed=True));self.assertEqual(code,200)
        inserted=json.loads(raw);self.assertEqual(len(inserted['additions']),1)
        code,html=self.request('/lecture.html'+query);self.assertEqual(code,200);self.assertIn(inserted['additions'][0]['id'].encode(),html)
        teacher='workspace_session='+self.accounts.login('202400000','SyntheticTeacher123!','fixture')[0]
        self.assertEqual(json.loads(self.request('/api/lecture-augmentation'+query,cookie=teacher)[1])['additions'],[])
        self.assertEqual(self.request('/api/lecture-augmentation/preview'+query,cookie=teacher)[0],404)
        self.assertEqual(self.request(data=self.data)[0],409)

    def test_auth_origin_visibility_and_retired_routes(self):
        self.assertEqual(self.request(data=self.data,cookie='')[0],403)
        self.assertEqual(self.request(data=self.data,origin='https://outside.invalid')[0],403)
        self.assertEqual(self.request(data=self.data,extra={'Content-Type':'text/plain'})[0],400)
        with self.accounts.connect() as db:db.execute("UPDATE teaching_lectures SET status='draft' WHERE course='linear-algebra' AND id='vectors'")
        self.assertEqual(self.request(data=self.data)[0],404);self.provider.assert_not_called()
        self.assertEqual(self.request('/slides')[0],410);self.assertEqual(self.request('/api/slides/projects')[0],410)

    def test_explicit_university_mode_has_no_operator_fallback(self):
        self.mode.return_value=True
        self.assertEqual(self.request(data=self.data)[0],401);self.provider.assert_not_called()
        self.assertEqual(self.app.REQUEST_LIMITS.active,0)

    def test_owner_bound_university_session_and_release_on_failure(self):
        from slidemate.app.llm import university as u
        self.mode.return_value=True
        sessions=u.Sessions(60);self.stack.enter_context(patch.object(u,'SESSIONS',sessions))
        sid=sessions.create('SYNTHETIC_USER_TOKEN','Qwen',owner='202400000')
        cookie=self.cookie+'; '+'slidemate_student'+'='+sid
        self.assertEqual(self.request(data=self.data,cookie=cookie)[0],401);self.provider.assert_not_called()
        sid=sessions.create('SYNTHETIC_USER_TOKEN','Qwen',owner='DEMO2026');cookie=self.cookie+'; '+'slidemate_student'+'='+sid
        with patch.object(u,'infer',side_effect=u.AccessError(429,'quota','Synthetic quota error')):
            code,raw=self.request(data=self.data,cookie=cookie)
        self.assertEqual(code,429);self.assertNotIn('SYNTHETIC_USER_TOKEN',raw.decode());self.assertFalse(sessions.get(sid).active);self.assertEqual(self.app.REQUEST_LIMITS.active,0)
        self.assertEqual(self.request('/api/lecture-augmentation?course=linear-algebra&lecture=vectors')[1].count(b'"version": 0'),1)
