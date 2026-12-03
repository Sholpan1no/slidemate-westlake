/* The practice panel (frontend/src/practice) mounts in the student reader and talks to /api/learning. */
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const {startWorkspace,studentPassword,teacherPassword}=require('./helpers/workspace.cjs');
(async()=>{
 const workspace=await startWorkspace({setup:`
import sys
sys.path.insert(0,os.path.join(os.getcwd(),'tests','app'))
from practice_fixture import chat_gateway
gateway,_=chat_gateway()
os.environ.update(OPENAI_API_KEY='SYNTHETIC_SHARED_SERVER_KEY',OPENAI_API_BASE='http://127.0.0.1:'+str(gateway.server_port)+'/v1',OPENAI_MODEL='synthetic-shared-deepseek',SLIDEMATE_APP_API_KIND='openai_compat')
`});let browser;
 try{
  const base=workspace.base;
  browser=await chromium.launch({headless:true,...(process.env.PLAYWRIGHT_CHROMIUM_CHANNEL?{channel:process.env.PLAYWRIGHT_CHROMIUM_CHANNEL}:{})});
  const teacher=await browser.newContext({viewport:{width:1440,height:1000}}),student=await browser.newContext({viewport:{width:1280,height:900}});
  for(const context of [teacher,student])await context.addInitScript(()=>{try{localStorage.setItem('westlake-ui-language','en');}catch{}});
  const errors=[];for(const context of [teacher,student])context.on('page',p=>p.on('pageerror',e=>errors.push(e.message)));
  async function login(context,id,password){
   const page=await context.newPage();await page.goto(base+'/student.html');
   await page.fill('#studentId',id);await page.fill('#password',password);
   await page.locator('[type=submit]').click();await page.waitForURL(base+(id==='202400000'?'/teacher':'/courses'));
   return page;
  }
  const tp=await login(teacher,'202400000',teacherPassword),sp=await login(student,'DEMO2026',studentPassword);
  await sp.getByRole('link',{name:/Open guided practice/}).click();
  await sp.getByRole('heading',{name:'Published questions'}).waitFor();
  await tp.goto(base+'/teacher/courses/linear-algebra');
  const chooser=tp.waitForEvent('filechooser');await tp.getByRole('button',{name:'Upload lecture',exact:true}).click();
  await (await chooser).setFiles(workspace.pdf);
  await tp.getByText('Uploaded as Draft. Review before publishing.',{exact:true}).waitFor();
  await tp.locator('.teaching-lecture').filter({hasText:'fixture'}).getByRole('link',{name:'Open',exact:true}).click();
  await tp.waitForURL(/\/teacher\/courses\/linear-algebra\/lectures\//);
  const lectureId=new URL(tp.url()).pathname.split('/').pop();
  const denied=await student.request.post(base+'/api/lecture-practice',{data:{action:'review',course:'linear-algebra',lecture:lectureId},headers:{Origin:base}});
  assert.equal(denied.status(),404,'unpublished lecture remains unavailable to a student');
  await tp.getByRole('button',{name:'Publish',exact:true}).click();
  await tp.getByRole('button',{name:'Unpublish',exact:true}).waitFor();
  const studentWrite=await student.request.post(base+'/api/lecture-practice',{data:{action:'curate',course:'linear-algebra',lecture:lectureId},headers:{Origin:base}});
  assert.equal(studentWrite.status(),403,'student cannot author a bank');
  // Student reader: one module entry mounts study events and the practice panel.
  const requests=[];sp.on('request',r=>{if(r.url().includes('/api/lecture-practice'))requests.push(JSON.parse(r.postData()||'{}'));});
  await sp.goto(base+'/lecture.html?course=linear-algebra&lecture='+lectureId);
  await sp.locator('.source-header').waitFor();
  await sp.keyboard.press('a');
  await sp.locator('#agentPanel').waitFor({state:'visible'});
  await sp.getByText('SlideMate AI is ready',{exact:true}).waitFor();
  assert.equal(await sp.locator('#universityToken').count(),0,'shared mode has no token input in the DOM');
  assert.equal(await sp.locator('#universityConnection').count(),0,'shared mode has no personal connection form');
  const readiness=await (await student.request.get(base+'/api/university/status')).json();
  assert.equal(readiness.required,false);assert.equal(readiness.configured,true);
  assert.equal(JSON.stringify(readiness).includes('SYNTHETIC_SHARED_SERVER_KEY'),false);
  await sp.locator('#agentInput').fill('Explain projection in one sentence.');
  await sp.locator('#agentSend').click();
  await sp.getByText('Synthetic course answer. [redacted]',{exact:true}).waitFor();
  assert.equal((await sp.locator('body').innerText()).includes('SYNTHETIC_SHARED_SERVER_KEY'),false);
  const anonymous=await browser.newContext();
  const noLogin=await anonymous.request.post(base+'/api/chat',{data:{question:'Hello'},headers:{Origin:base}});
  assert.equal(noLogin.status(),403,'shared AI requires a workspace account');await anonymous.close();
  await sp.locator('#agentClose').click();
  const launcher=sp.locator('.sm-practice-launcher');await launcher.waitFor();
  assert.equal(await launcher.getAttribute('aria-expanded'),'false');
  await launcher.click();
  const panel=sp.locator('.sm-practice');await panel.waitFor();
  assert.equal(await launcher.getAttribute('aria-expanded'),'true');
  assert.match(await panel.locator('.sm-condition').innerText(),/Try first|先尝试/);
  await panel.getByText(/No published questions/).waitFor();
  assert.equal(requests.length,1);assert.equal(requests[0].action,'catalogue');
  assert.equal(requests[0].course,'linear-algebra');assert.equal(requests[0].lecture,lectureId);
  await panel.locator('.sm-close').click();
  assert.equal(await sp.locator('.sm-practice-host').isHidden(),true);
  // Instructor authoring uses Curator -> Questioner <-> Critic, with a separate review gate.
  const review=tp.locator('.practice-review');await review.waitFor();
  await review.getByLabel('Send the lecture text and notes to the configured AI provider for drafting.',{exact:true}).check();
  await review.getByRole('button',{name:'Extract lecture concepts',exact:true}).click();
  await review.getByLabel('Learning objective',{exact:true}).waitFor();
  await review.getByRole('button',{name:'Draft questions for this concept',exact:true}).click();
  await review.locator('.practice-task').first().locator('summary').click();
  await review.getByLabel('Private worked answer',{exact:true}).first().waitFor();
  assert.equal(await review.locator('fieldset').count(),3);
  await review.getByLabel('I reviewed the included questions, source evidence, private criteria, misconceptions and worked answers.',{exact:true}).check();
  await review.getByRole('button',{name:'Publish reviewed questions',exact:true}).click();
  await review.getByRole('status').getByText('Reviewed practice is published.',{exact:false}).waitFor();
  await sp.reload();
  const catalogueResponse=sp.waitForResponse(r=>r.url().includes('/api/lecture-practice'));
  await sp.locator('.sm-practice-launcher').click();
  const catalogue=await (await catalogueResponse).json();
  assert.equal(catalogue.concepts?.[0]?.tasks?.length,3,JSON.stringify(catalogue));
  await sp.locator('.sm-task').filter({hasText:'Explain'}).click();
  const active=sp.locator('.sm-session');
  await active.locator('.sm-question').waitFor();
  assert.equal(await sp.locator('#sourcePageJump').inputValue(),'1');
  assert.equal(await panel.locator('.sm-counter').innerText(),'Question 1 of 3');
  assert.match(await active.locator('.sm-slide mark').first().innerText(),/maps perpendicular vectors to zero/);
  async function checkLayout(stacked) {
    const source=await active.locator('.sm-source').boundingBox();
    const question=await active.locator('.sm-question-card').boundingBox();
    const feedback=await active.locator('.sm-feedback').boundingBox();
    assert.ok(stacked ? source.y+source.height<=question.y : source.x+source.width<=question.x);
    assert.ok(feedback.y>=question.y+question.height);
    assert.equal(await sp.locator('.sm-practice-host').evaluate(el=>el.scrollWidth<=el.clientWidth),true);
  }
  await checkLayout(false);
  assert.equal(await active.getByRole('button',{name:'Get a hint',exact:true}).isDisabled(),true);
  assert.equal(await active.getByRole('button',{name:'Show explanation',exact:true}).count(),0);
  await active.getByRole('textbox',{name:'Your reasoning'}).fill('Please tell me the answer immediately.');
  await active.getByRole('button',{name:'Check answer',exact:true}).click();
  await active.getByText('Give your own reasoning before asking for help.',{exact:true}).waitFor();
  assert.equal(await active.getByRole('button',{name:'Get a hint',exact:true}).isDisabled(),true);
  await active.getByRole('textbox',{name:'Your reasoning'}).fill('I think the perpendicular vector flips across the line.');
  await active.getByRole('button',{name:'Check answer',exact:true}).click();
  await active.getByRole('button',{name:'Get a hint',exact:true}).waitFor({state:'visible'});
  await active.getByRole('button',{name:'Get a hint',exact:true}).click();
  await active.locator('.sm-hints').waitFor();
  assert.equal(await active.getByRole('button',{name:'Get a hint',exact:true}).isDisabled(),true);
  assert.equal(await active.locator('.sm-explanation').count(),0);
  await active.getByRole('textbox',{name:'Your reasoning'}).fill('Its projection is zero because it has no component along the line.');
  await active.getByRole('button',{name:'Check answer',exact:true}).click();
  await active.getByRole('button',{name:'Show explanation',exact:true}).click();
  await active.locator('.sm-explanation').waitFor();
  assert.match(await active.locator('.sm-explanation').innerText(),/zero/);
  if(process.env.SLIDEMATE_SCREENSHOT_DIR) await sp.screenshot({path:process.env.SLIDEMATE_SCREENSHOT_DIR+'/practice-desktop.png'});
  await sp.setViewportSize({width:390,height:844});
  await checkLayout(true);
  assert.equal(await sp.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
  if(process.env.SLIDEMATE_SCREENSHOT_DIR){
    await sp.screenshot({path:process.env.SLIDEMATE_SCREENSHOT_DIR+'/practice-mobile.png',fullPage:true});
    await tp.screenshot({path:process.env.SLIDEMATE_SCREENSHOT_DIR+'/instructor-review.png',fullPage:true});
  }
  await active.getByRole('button',{name:'Source · Slide 1'}).click();
  assert.equal(await sp.locator('.sm-practice-host').isVisible(),false);
  await launcher.click();
  assert.match(await active.locator('.sm-explanation').innerText(),/zero/);
  await sp.getByRole('button',{name:'All questions',exact:false}).click();
  await sp.getByRole('heading',{name:'Published questions'}).waitFor();
  await sp.keyboard.press('Escape');
  assert.equal(await launcher.getAttribute('aria-expanded'),'false');
  // Instructor preview must not mount the panel.
  await tp.goto(base+'/teacher/courses/linear-algebra/lectures/'+lectureId);
  const frame=tp.frameLocator('iframe').first();await frame.locator('.source-header').waitFor();
  assert.equal(await frame.locator('.sm-practice-launcher').count(),0,'preview shows no practice panel');
  assert.deepEqual(errors,[]);
  console.log('All five agents passed through the real shared Chat Completions adapter; no personal token UI, authenticated access, review, practice and mobile layout passed (local synthetic gateway).');
 }finally{if(browser)await browser.close();await workspace.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
