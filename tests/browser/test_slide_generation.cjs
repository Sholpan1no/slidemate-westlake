/* Acceptance against an existing lecture and real server. Only provider transport is a fixture. */
const {chromium}=require('playwright');const assert=require('node:assert/strict');const fs=require('node:fs'),path=require('node:path');
const {startWorkspace,studentPassword,teacherPassword}=require('./helpers/workspace.cjs');
(async()=>{const setup="os.environ['PPT_AI_MODE']='university'\n"+fs.readFileSync(path.join(__dirname,'helpers/slides-model-fixture.py'),'utf8');const workspace=await startWorkspace({setup});let browser;
const output=path.join(__dirname,'../results/browser/augmentation');fs.mkdirSync(output,{recursive:true});
try{
 browser=await chromium.launch({headless:true,...(process.env.PLAYWRIGHT_CHROMIUM_CHANNEL?{channel:process.env.PLAYWRIGHT_CHROMIUM_CHANNEL}:{})});
 const student=await browser.newContext({viewport:{width:1440,height:1000}}),teacher=await browser.newContext({viewport:{width:1440,height:1000}});const errors=[];
 for(const ctx of [student,teacher])ctx.on('page',p=>p.on('pageerror',e=>errors.push(e.message)));
 async function openPanel(p){await p.locator('#augmentationToggle').click();await p.waitForFunction(()=>document.querySelector('#augmentationPanel').getAttribute('aria-busy')==='false');}
 async function login(ctx,id,pw){const p=await ctx.newPage();await p.goto(workspace.base+'/student.html');await p.fill('#studentId',id);await p.fill('#password',pw);await p.locator('[type=submit]').click();await p.waitForURL(id==='DEMO2026'?'**/courses':'**/teacher');return p;}
 const page=await login(student,'DEMO2026',studentPassword);
 assert.equal(await page.getByRole('link',{name:'Slide studio',exact:true}).count(),0);
 assert.equal((await student.request.get(workspace.base+'/slides')).status(),410);
 const lectureURL=workspace.base+'/lecture.html?course=linear-algebra&lecture=vectors';
 await page.goto(lectureURL+'#6');await page.locator('#augmentationToggle').waitFor();await page.evaluate(()=>PPTI18n.setLanguage('en'));await page.waitForFunction(()=>PPTDeck.current()===5);
 const baseline=await page.locator('#deck>.slide').evaluateAll(nodes=>nodes.map(s=>({id:s.dataset.id,title:s.dataset.title,text:s.querySelector('.slide-body').innerText,html:s.querySelector('.slide-body').innerHTML})));
 const originalIds=baseline.map(s=>s.id);assert.equal(originalIds.length,7);
 await openPanel(page);await page.locator('#augmentationInstruction').fill('Explain this projection with a mathematical derivation.');
 await page.locator('#augmentationGenerate').click();await page.locator('#augmentationStatus[data-error=true]').waitFor();assert.match(await page.locator('#augmentationStatus').innerText(),/Confirm/);
 await page.locator('#augmentationConsent').check();await page.locator('#augmentationGenerate').click();await page.locator('#augmentationStatus[data-error=true]').waitFor();assert.match(await page.locator('#augmentationStatus').innerText(),/Connect|session/i);
 assert.equal(await page.locator('#deck>.slide').count(),7);
 // Reuse the lecture's existing connection interface, never a duplicate studio form.
 await page.locator('#augmentationConnection').click();await page.locator('#universityToken').fill('synthetic-augmentation-token');await page.locator('#universityConnect').click();await page.locator('#universityState').filter({hasText:/Connected|已连接/}).waitFor({state:'attached'});await page.locator('#agentClose').click();
 await openPanel(page);await page.locator('#augmentationObjective').fill('Explain why projection preserves one direction and removes the perpendicular direction.');await page.locator('#augmentationConsent').check();await page.locator('#augmentationGenerate').click();await page.locator('#augmentationStatus').filter({hasText:/Preview ready/}).waitFor();
 await page.frameLocator('#augmentationPreview').locator('.augmentation-slide').waitFor();assert.equal(await page.frameLocator('#augmentationPreview').locator('.augmentation-slide').count(),1);
 assert.equal(await page.locator('#deck>.slide').count(),7,'Preview must not insert any slide');assert.match(await page.locator('#augmentationPlacement').innerText(),/6.*7/);
 await page.screenshot({path:path.join(output,'preview-1440.png')});
 const stateBefore=await (await student.request.get(workspace.base+'/api/lecture-augmentation?course=linear-algebra&lecture=vectors')).json();const additionId=stateBefore.proposal.id;
 await page.locator('#augmentationInsert').click();await page.waitForFunction(id=>document.querySelector('#deck>.slide.active')?.dataset.id===id,additionId);assert.equal(await page.locator('#deck>.slide').count(),8);
 const route=await page.locator('#deck>.slide').evaluateAll(nodes=>nodes.map(s=>s.dataset.id));assert.deepEqual(route.slice(5,8),['vectors-6',additionId,'vectors-7']);assert.deepEqual(route.filter(id=>!id.startsWith('ai-')),originalIds);
 const originalContent=await page.locator('#deck>.slide:not([data-augmentation])').evaluateAll(nodes=>nodes.map(s=>({id:s.dataset.id,title:s.dataset.title,text:s.querySelector('.slide-body').innerText,html:s.querySelector('.slide-body').innerHTML})));
 assert.deepEqual(originalContent,baseline,'Original IDs and content must remain byte-equivalent in the rendered slide body');
 assert.match(await page.locator('#deck>.slide.active').innerText(),/AI-generated addition/);
 // Inline-context editing, explicit save and reopening.
 await openPanel(page);await page.locator('#augmentationEditTitle').fill('My projection explanation');await page.locator('#augmentationAdvanced>summary').click();await page.locator('#augmentationEditNotes').fill('Remember: the perpendicular component is removed.');await page.locator('#augmentationSave').click();
 await page.waitForFunction(()=>document.querySelector('#deck>.slide.active')?.dataset.title==='My projection explanation');await page.goto(lectureURL+'#slide='+additionId);await page.waitForFunction(id=>document.querySelector('#deck>.slide.active')?.dataset.id===id,additionId);
 assert.match(await page.locator('#deck>.slide.active .presenter-notes').textContent(),/perpendicular component/);
 assert.deepEqual(await page.locator('#deck>.slide').evaluateAll(n=>n.map(s=>s.dataset.id)),route);
 await openPanel(page);assert.equal(await page.locator('#augmentationEditTitle').inputValue(),'My projection explanation');
 // A failed regeneration retains both the saved addition and the request.
 await page.locator('#augmentationRegeneration>summary').click();
 await page.fill('#augmentationInstruction','fail request');await page.locator('#augmentationConsent').check();await page.locator('#augmentationGenerate').click();await page.locator('#augmentationStatus[data-error=true]').waitFor();await page.screenshot({path:path.join(output,'regeneration-error-1440.png')});assert.equal(await page.locator('#augmentationInstruction').inputValue(),'fail request');assert.equal(await page.locator('#deck>.slide.active').getAttribute('data-title'),'My projection explanation');
 await page.fill('#augmentationInstruction','Generate two slides');await page.locator('#augmentationGenerate').click();await page.locator('#augmentationStatus[data-error=true]').waitFor();assert.match(await page.locator('#augmentationStatus').innerText(),/exactly one/);
 await page.fill('#augmentationInstruction','Simplify the explanation and keep the mathematical notation.');await page.locator('#augmentationGenerate').click();await page.locator('#augmentationStatus').filter({hasText:/Preview ready/}).waitFor();assert.equal(await page.locator('#deck>.slide.active').getAttribute('data-title'),'My projection explanation');await page.locator('#augmentationInsert').click();await page.waitForFunction(()=>document.querySelector('#deck>.slide.active')?.dataset.title==='Revised explanation');assert.equal(await page.locator('#deck>.slide').count(),8);
 // Reorder only the addition to another original gap; preserve all originals.
 await openPanel(page);await page.locator('#augmentationMovement>summary').click();await page.locator('#augmentationAnchor').selectOption('vectors-3');await page.locator('#augmentationPosition').selectOption('before');await page.locator('#augmentationMove').click();await page.waitForFunction(id=>document.querySelectorAll('#deck>.slide')[2]?.dataset.id===id,additionId);
 await openPanel(page);await page.locator('#augmentationUndo').click();await page.waitForFunction(id=>document.querySelectorAll('#deck>.slide')[6]?.dataset.id===id,additionId);
 await openPanel(page);await page.locator('#augmentationRedo').click();await page.waitForFunction(id=>document.querySelectorAll('#deck>.slide')[2]?.dataset.id===id,additionId);
 // Stable original deep links and analytics still address originals.
 await page.goto(lectureURL+'#6');await page.waitForFunction(()=>document.querySelector('#deck>.slide.active')?.dataset.id==='vectors-6');
 assert.equal(await page.locator('#deck>.slide:not([data-augmentation])').count(),7);
 // Presenter and notes use the composed view; sidebar labels distinguish additions.
 await page.goto(lectureURL+'#slide='+additionId);await page.waitForFunction(id=>document.querySelector('#deck>.slide.active')?.dataset.id===id,additionId);
 const popup=page.waitForEvent('popup');await page.locator('.source-more summary').click();await page.getByRole('button',{name:'Presenter view',exact:true}).click();const speaker=await popup;await speaker.locator('#currentTitle').filter({hasText:'Revised explanation'}).waitFor();await speaker.locator('#endPresentation').click();await speaker.close();
 for(const width of [1440,768,390]){await page.setViewportSize({width,height:1000});await page.reload();await page.waitForFunction(id=>document.querySelector('#deck>.slide.active')?.dataset.id===id,additionId);await openPanel(page);await page.evaluate(async()=>{await document.fonts.ready;await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));});await page.screenshot({path:path.join(output,`editor-${width}.png`)});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);}
 await page.locator('#augmentationAdvanced>summary').click();await page.locator('#augmentationEditNotes').scrollIntoViewIfNeeded();await page.screenshot({path:path.join(output,'editor-390-fields.png')});await page.emulateMedia({reducedMotion:'reduce'});await page.locator('#augmentationClose').click();await page.locator('#sourceNext').click();await page.waitForFunction(()=>!document.querySelector('#deck>.slide.active')?.dataset.augmentation);
 // Teacher additions are private, and the same in-context action exists for teachers.
 const tp=await login(teacher,'202400000',teacherPassword);await tp.goto(lectureURL+'#6');await tp.locator('#augmentationToggle').waitFor();await tp.evaluate(()=>PPTI18n.setLanguage('en'));assert.equal(await tp.locator('#deck>.slide').count(),7);await openPanel(tp);await tp.locator('#augmentationInstruction').fill('Provide an explanation for teaching this concept.');await tp.locator('#augmentationConsent').check();
 // No student token leaks into a different browser/account.
 await tp.locator('#augmentationGenerate').click();await tp.locator('#augmentationStatus[data-error=true]').waitFor();
 // PDF originals remain readable and can receive an addition through the same viewer.
 const upload=await teacher.request.post(workspace.base+'/api/teacher/upload?course=linear-algebra',{headers:{'Origin':workspace.base,'Content-Type':'application/octet-stream','X-Filename':'fixture.pdf'},data:fs.readFileSync(workspace.pdf)});assert.equal(upload.status(),200);const pdfLecture=(await upload.json()).id;
 await tp.goto(workspace.base+`/lecture.html?course=linear-algebra&lecture=${pdfLecture}&preview=1`);await tp.locator('.source-page-image').first().waitFor();assert.equal(await tp.locator('#augmentationToggle').count(),1);
 await tp.evaluate(()=>PPTI18n.setLanguage('en'));const pdfOriginals=await tp.locator('#deck>.slide').evaluateAll(nodes=>nodes.map(s=>({id:s.dataset.id,html:s.innerHTML})));
 await openPanel(tp);await tp.fill('#augmentationInstruction','Use a diagram to explain this projection for teaching.');await tp.check('#augmentationConsent');await tp.click('#augmentationConnection');await tp.fill('#universityToken','synthetic-teacher-token');await tp.click('#universityConnect');await tp.locator('#universityState').filter({hasText:/Connected|已连接/}).waitFor({state:'attached'});await tp.click('#agentClose');
 await openPanel(tp);assert.match(await tp.inputValue('#augmentationInstruction'),/diagram/);await tp.click('#augmentationGenerate');await tp.locator('#augmentationStatus').filter({hasText:/Preview ready/}).waitFor();await tp.frameLocator('#augmentationPreview').locator('svg.augmentation-diagram').waitFor();assert.equal(await tp.locator('#deck>.slide').count(),2);await tp.screenshot({path:path.join(output,'teacher-pdf-preview.png')});await tp.click('#augmentationInsert');await tp.waitForFunction(()=>document.querySelectorAll('#deck>.slide').length===3);
 const pdfState=await(await teacher.request.get(workspace.base+`/api/lecture-augmentation?course=linear-algebra&lecture=${pdfLecture}`)).json();const pdfAI=pdfState.additions[0].id;
 assert.deepEqual(await tp.locator('#deck>.slide').evaluateAll(n=>n.map(s=>s.dataset.id)),[pdfOriginals[0].id,pdfAI,pdfOriginals[1].id]);assert.deepEqual(await tp.locator('#deck>.slide:not([data-augmentation])').evaluateAll(nodes=>nodes.map(s=>({id:s.dataset.id,html:s.innerHTML}))),pdfOriginals);
 await tp.reload();await tp.locator('.augmentation-slide').waitFor();assert.equal(await tp.locator('.source-page-image').count(),2);assert.equal(pdfState.role,'teacher');assert.ok(!JSON.stringify(pdfState).includes('synthetic-teacher-token'));
 const privateContent=await page.evaluate(()=>JSON.stringify(localStorage));assert.ok(!privateContent.includes('synthetic-augmentation-token'));assert.ok(!JSON.stringify(stateBefore).includes('synthetic-augmentation-token'));
 await tp.goto(lectureURL+'#6');assert.equal(await tp.locator('#deck>.slide').count(),7,'Teacher must not see student additions');
 // Delete and undo are persistent; original content/order are always retained.
 await page.setViewportSize({width:1440,height:1000});await page.goto(lectureURL+'#slide='+additionId);await openPanel(page);page.once('dialog',d=>d.accept());await page.locator('#augmentationDelete').click();await page.waitForFunction(()=>document.querySelectorAll('#deck>.slide').length===7);
 await openPanel(page);await page.locator('#augmentationUndo').click();await page.waitForFunction(()=>document.querySelectorAll('#deck>.slide').length===8);
 assert.deepEqual(await page.locator('#deck>.slide:not([data-augmentation])').evaluateAll(n=>n.map(s=>s.dataset.id)),originalIds);
 assert.deepEqual(errors,[]);await student.close();await teacher.close();
 console.log('PASS: existing 7-slide lecture → select original 6 → exactly one AI preview → confirm insertion between originals → unchanged original IDs/content → edit/save/reopen → failed regeneration/two-slide rejection → regenerate/confirm → move/undo/redo → source deep links/presenter → responsive layouts → teacher isolation/PDF preview and confirmed insertion → deletion/undo. Mocked provider transport, no live model calls.');
}finally{if(browser)await browser.close();await workspace.close();}})().catch(e=>{console.error(e);process.exitCode=1;});
