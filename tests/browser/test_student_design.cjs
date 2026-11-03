/* Real same-origin authentication against a disposable server; no campus or AI calls. */
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const {startWorkspace,studentPassword}=require('./helpers/workspace.cjs');
(async()=>{
 const workspace=await startWorkspace();
 let browser;
 try{
  const base=workspace.base;
  browser=await chromium.launch({headless:true,...(process.env.PLAYWRIGHT_CHROMIUM_CHANNEL?{channel:process.env.PLAYWRIGHT_CHROMIUM_CHANNEL}:{})});
  for(const width of [1440,768,390,360]){
   const context=await browser.newContext({viewport:{width,height:1000}});
   try{
    const page=await context.newPage(),errors=[],external=[];
    page.on('pageerror',e=>errors.push(e.message));
    await page.route('**/*',route=>{
     if(new URL(route.request().url()).origin!==base){external.push(route.request().url());return route.abort();}
     return route.continue();
    });
    await page.goto(base+'/student.html');
    assert.equal(await page.inputValue('#studentId'),'');assert.equal(await page.inputValue('#password'),'');
    assert.equal(await page.locator('#fillDemo,.access-badge,.demo-note,#idHelp,#passwordHelp,.login-card .fine').count(),0);
    async function rejected(id,password){
     await page.fill('#studentId',id);await page.fill('#password',password);
     const response=page.waitForResponse(r=>r.url()===base+'/api/auth/login'&&r.request().method()==='POST');
     await page.locator('[type=submit]').click();assert.equal((await response).status(),401);
     await page.waitForFunction(()=>document.querySelector('#loginStatus').textContent==='Incorrect ID or password'&&!document.querySelector('[type=submit]').disabled);
     assert.equal(await page.inputValue('#password'),'');
     assert.equal(await page.getAttribute('#password','type'),'password');
    }
    await rejected('','');await rejected('unknown-'+width,'fictional-wrong');
    await rejected('DEMO2026','fictional-wrong');
    await page.fill('#studentId','DEMO2026');await page.fill('#password',studentPassword);
    await page.click('#togglePassword');assert.equal(await page.getAttribute('#password','type'),'text');
    await page.click('#togglePassword');assert.equal(await page.getAttribute('#password','type'),'password');
    const login=page.waitForResponse(r=>r.url()===base+'/api/auth/login'&&r.request().method()==='POST');
    await page.locator('[type=submit]').press('Enter');assert.equal((await login).status(),200);
    await page.waitForURL(base+'/courses');await page.waitForSelector('.course-card');
    assert.equal(await page.locator('#courseGrid .course-card').count(),4);
    assert.match(await page.locator('.student-profile').innerText(),/Demo Student[\s\S]*DEMO2026/);
    assert.equal(await page.locator('a[href="progress.html"],a[href="discussions.html"]').count(),2);
    await page.reload();await page.waitForSelector('.course-card');
    await page.locator('[data-filter="Mathematics"]').click();await page.waitForFunction(()=>document.querySelectorAll('#courseGrid .course-card').length===2);
    await page.fill('#courseSearch','not-a-real-course');await page.waitForFunction(()=>document.querySelectorAll('#courseGrid .course-card').length===0);
    await page.fill('#courseSearch','');await page.click('[data-filter="all"]');
    await page.getByRole('button',{name:'Linear Algebra',exact:true}).click();await page.waitForSelector('#lectureDialog[open]');
    await page.keyboard.press('Escape');await page.waitForSelector('#lectureDialog[open]',{state:'detached'});
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
    const logout=page.waitForResponse(r=>r.url()===base+'/api/auth/logout');
    await page.getByRole('link',{name:'Sign out',exact:true}).click();assert.equal((await logout).status(),200);
    await page.waitForURL(base+'/student.html');
    assert.equal(await page.inputValue('#studentId'),'');assert.equal(await page.inputValue('#password'),'');
    await page.goto(base+'/courses');await page.waitForURL(base+'/student.html');
    assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
    console.log(`${width}px: empty login, generic failures, real login/logout, session, courses, filters, dialog and overflow passed`);
   }finally{await context.close();}
  }
 }finally{
  if(browser)await browser.close();
  await workspace.close();
 }
})().catch(e=>{console.error(e);process.exitCode=1;});
