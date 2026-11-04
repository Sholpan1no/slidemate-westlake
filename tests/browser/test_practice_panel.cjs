/* The practice panel (frontend/src/practice) mounts in the student reader and talks to /api/learning. */
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const {startWorkspace,studentPassword,teacherPassword}=require('./helpers/workspace.cjs');
(async()=>{
 const workspace=await startWorkspace();let browser;
 try{
  const base=workspace.base;
  browser=await chromium.launch({headless:true,...(process.env.PLAYWRIGHT_CHROMIUM_CHANNEL?{channel:process.env.PLAYWRIGHT_CHROMIUM_CHANNEL}:{})});
  const teacher=await browser.newContext({viewport:{width:1440,height:1000}}),student=await browser.newContext({viewport:{width:1280,height:900}});
  const errors=[];for(const context of [teacher,student])context.on('page',p=>p.on('pageerror',e=>errors.push(e.message)));
  async function login(context,id,password){
   const page=await context.newPage();await page.goto(base+'/student.html');
   await page.fill('#studentId',id);await page.fill('#password',password);
   await page.locator('[type=submit]').click();await page.waitForURL(base+(id==='202400000'?'/teacher':'/courses'));
   return page;
  }
  const tp=await login(teacher,'202400000',teacherPassword),sp=await login(student,'DEMO2026',studentPassword);
  await tp.goto(base+'/teacher/courses/linear-algebra');
  const chooser=tp.waitForEvent('filechooser');await tp.getByRole('button',{name:'Upload lecture',exact:true}).click();
  await (await chooser).setFiles(workspace.pdf);
  await tp.getByText('Uploaded as Draft. Review before publishing.',{exact:true}).waitFor();
  await tp.locator('.teaching-lecture').filter({hasText:'fixture'}).getByRole('link',{name:'Open',exact:true}).click();
  await tp.waitForURL(/\/teacher\/courses\/linear-algebra\/lectures\//);
  const lectureId=new URL(tp.url()).pathname.split('/').pop();
  await tp.getByRole('button',{name:'Publish',exact:true}).click();
  await tp.getByRole('button',{name:'Unpublish',exact:true}).waitFor();
  // Student reader: one module entry mounts study events and the practice panel.
  const requests=[];sp.on('request',r=>{if(r.url().includes('/api/learning'))requests.push(JSON.parse(r.postData()||'{}'));});
  await sp.goto(base+'/lecture.html?course=linear-algebra&lecture='+lectureId);
  await sp.locator('.source-header').waitFor();
  const launcher=sp.locator('.sm-practice-launcher');await launcher.waitFor();
  assert.equal(await launcher.getAttribute('aria-expanded'),'false');
  await launcher.click();
  const panel=sp.locator('.sm-practice');await panel.waitFor();
  assert.equal(await launcher.getAttribute('aria-expanded'),'true');
  assert.match(await panel.locator('.sm-condition').innerText(),/Try first|先尝试/);
  await panel.getByText(/No reviewed questions|还没有已审核/).waitFor();
  assert.equal(requests.length,1);assert.equal(requests[0].action,'catalogue');
  assert.equal(requests[0].course,'linear-algebra');assert.equal(requests[0].lecture,lectureId);
  await panel.locator('.sm-close').click();
  assert.equal(await sp.locator('.sm-practice-host').isHidden(),true);
  // Instructor preview must not mount the panel.
  await tp.goto(base+'/teacher/courses/linear-algebra/lectures/'+lectureId);
  const frame=tp.frameLocator('iframe').first();await frame.locator('.source-header').waitFor();
  assert.equal(await frame.locator('.sm-practice-launcher').count(),0,'preview shows no practice panel');
  assert.deepEqual(errors,[]);
  console.log('Practice panel mounts for students, scopes /api/learning to the lecture, and stays out of instructor previews.');
 }finally{if(browser)await browser.close();await workspace.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
