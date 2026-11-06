/* Generated two-page PDF; disposable accounts; no third-party lecture or model call. */
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const {startWorkspace,studentPassword,teacherPassword}=require('./helpers/workspace.cjs');
(async()=>{
 const workspace=await startWorkspace();let browser;
 try{
  const base=workspace.base;
  browser=await chromium.launch({headless:true,...(process.env.PLAYWRIGHT_CHROMIUM_CHANNEL?{channel:process.env.PLAYWRIGHT_CHROMIUM_CHANNEL}:{})});
  const teacher=await browser.newContext({viewport:{width:1440,height:1000}}),student=await browser.newContext({viewport:{width:390,height:844}});
  const errors=[];for(const context of [teacher,student])context.on('page',p=>p.on('pageerror',e=>errors.push(e.message)));
  async function login(context,id,password){
   const page=await context.newPage();await page.goto(base+'/student.html');
   await page.fill('#studentId',id);await page.fill('#password',password);
   await page.locator('[type=submit]').click();await page.waitForURL(base+(id==='202400000'?'/teacher':'/courses'));
   return page;
  }
  const tp=await login(teacher,'202400000',teacherPassword),sp=await login(student,'DEMO2026',studentPassword);
  assert.match(await tp.locator('h1').innerText(),/Demo Teacher/);
  await tp.goto(base+'/teacher/courses/linear-algebra');
  const chooser=tp.waitForEvent('filechooser');await tp.getByRole('button',{name:'Upload lecture',exact:true}).click();
  await (await chooser).setFiles(workspace.pdf);
  await tp.getByText('Uploaded as Draft. Review before publishing.',{exact:true}).waitFor();
  const row=tp.locator('.teaching-lecture').filter({hasText:'fixture'});
  assert.equal(await row.count(),1);assert.match(await row.innerText(),/Draft/);
  const catalog=await student.request.get(base+'/api/courses');
  assert.equal(JSON.stringify(await catalog.json()).includes('fixture'),false,'Draft must stay out of student catalog');
  await row.getByRole('link',{name:'Open',exact:true}).click();
  await tp.waitForURL(/\/teacher\/courses\/linear-algebra\/lectures\//);
  const lectureId=new URL(tp.url()).pathname.split('/').pop();
  await tp.getByRole('button',{name:'Publish',exact:true}).click();
  await tp.getByRole('button',{name:'Unpublish',exact:true}).waitFor();
  await tp.locator('.teaching-panel textarea').fill('Compare the line and perpendicular directions.');
  await tp.getByRole('button',{name:'Save note',exact:true}).click();
  await tp.getByText('Note saved and visible to students.',{exact:true}).waitFor();
  const saved=await teacher.request.get(base+'/api/teacher/lecture?course=linear-algebra&lecture='+lectureId);
  assert.equal((await saved.json()).notes['1'],'Compare the line and perpendicular directions.');
  await tp.getByRole('button',{name:'Slide 2: 0 questions',exact:true}).click();
  await tp.locator('.teaching-panel textarea').fill('Unsaved second-slide draft');
  await tp.getByRole('button',{name:'Slide 1: 0 questions',exact:true}).click();
  assert.equal(await tp.locator('.teaching-panel textarea').inputValue(),'Compare the line and perpendicular directions.');
  await tp.getByRole('button',{name:'Slide 2: 0 questions',exact:true}).click();
  assert.equal(await tp.locator('.teaching-panel textarea').inputValue(),'Unsaved second-slide draft');
  await tp.getByRole('button',{name:'Slide 1: 0 questions',exact:true}).click();
  await sp.goto(base+'/lecture.html?course=linear-algebra&lecture='+lectureId);
  await sp.locator('.source-header').waitFor();await sp.locator('.source-page-image').first().waitFor();
  assert.match(await sp.locator('.source-title-block h1').innerText(),/fixture/i);
  assert.equal(await sp.locator('.source-page-image').first().evaluate(img=>img.complete&&img.naturalWidth>0),true);
  assert.equal(await sp.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'Mobile reader must fit');
  const pdf=await sp.locator('.source-download').getAttribute('href');
  const download=await student.request.get(new URL(pdf,base).href);
  assert.equal(download.status(),200);assert.deepEqual(await download.body(),fs.readFileSync(workspace.pdf));
  // Opening the assistant retains a local draft without contacting any upstream.
  await sp.locator('#agentLauncher').click();await sp.locator('#agentInput').fill('Explain the direction that projection removes.');
  assert.equal(await sp.locator('#agentInput').inputValue(),'Explain the direction that projection removes.');
  await sp.locator('#agentClose').click();
  await sp.evaluate(()=>PPTI18n.setLanguage('en'));await sp.locator('#sourceLanguage').click();assert.equal(await sp.locator('#sourceLanguage').innerText(),'English');assert.match(await sp.locator('#augmentationToggle').innerText(),/添加讲解/);
  await sp.locator('#sourceLanguage').click();
  fs.mkdirSync(path.join(__dirname,'../../results/browser'),{recursive:true});
  await tp.screenshot({path:path.join(__dirname,'../../results/browser/teacher.png')});
  await sp.screenshot({path:path.join(__dirname,'../../results/browser/student-reader.png')});
  await tp.getByRole('button',{name:'Unpublish',exact:true}).click();await tp.getByRole('button',{name:'Publish',exact:true}).waitFor();
  assert.equal((await student.request.get(base+'/lecture.html?course=linear-algebra&lecture='+lectureId)).status(),404);
  assert.deepEqual(errors,[]);await teacher.close();await student.close();
  console.log('Teacher login → generated PDF upload → draft isolation → publish → note → mobile student reader → exact PDF download → language → unpublish passed. No provider calls.');
 }finally{if(browser)await browser.close();await workspace.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
