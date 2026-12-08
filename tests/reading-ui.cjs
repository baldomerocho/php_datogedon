const {chromium}=require('playwright');const assert=require('node:assert/strict');
(async()=>{
 const base=process.env.SITE_URL||'http://127.0.0.1:8094';const browser=await chromium.launch(process.env.CHROME_CHANNEL?{channel:process.env.CHROME_CHANNEL}:{});
 for(const width of [390,1440])for(const colorScheme of ['light','dark']){
  const page=await browser.newPage({viewport:{width,height:900},colorScheme});
  await page.goto(base+'/web/integracion-ia-1/');
  assert.equal(await page.locator('.newsletter').count(),1);
  assert.equal(await page.locator('.key-dates li').count(),2);assert.ok(await page.locator('.article-update time').getAttribute('datetime'));
  assert.equal(await page.locator('.video-summary nav a').count(),2);
  assert.equal(await page.locator('.translation-link a').getAttribute('hreflang'),'en');
  assert.equal(await page.locator('link[hreflang]').count(),2);
  assert.ok(await page.evaluate(()=>document.querySelector('.newsletter').compareDocumentPosition(document.querySelector('#comments'))&Node.DOCUMENT_POSITION_FOLLOWING));
  const input=page.locator('.newsletter input[type=email]');const id=await input.getAttribute('id');assert.equal(await page.locator('.newsletter label').getAttribute('for'),id);
  assert.equal(await page.locator('.newsletter a[href$="/privacidad/"]').count(),1);
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await page.goto(base+'/web/reading-english/');assert.equal(await page.locator('html').getAttribute('lang'),'en');
  const graph=await page.locator('script.rank-math-schema').textContent();assert.ok(graph.includes('"inLanguage":"en"'));
  await page.goto(base);assert.equal(await page.locator('.newsletter').count(),1);
  assert.ok(await page.evaluate(()=>document.querySelector('.newsletter').compareDocumentPosition(document.querySelector('.edition-topics'))&Node.DOCUMENT_POSITION_FOLLOWING));
  await page.goto(base+'/temas/');assert.ok(await page.locator('.topic-group').count());assert.ok(!(await page.locator('.topic-directory').allTextContents()).join('').includes('1 artículos'));
  await page.close();
 }
 const page=await browser.newPage();await page.addInitScript(()=>window._paq=[]);await page.goto(base+'/web/integracion-ia-1/');
 const form=page.locator('.newsletter form');await form.evaluate(el=>el.addEventListener('submit',e=>e.preventDefault()));
 await form.locator('input[type=email]').fill('private-audit@example.invalid');await form.locator('input[type=submit]').click();
 await form.evaluate(el=>{const response=document.createElement('div');response.className='mc4wp-success';response.textContent='Check your email';el.append(response);});
 await page.waitForTimeout(100);
 const events=await page.evaluate(()=>window._paq.filter(x=>x[0]==='trackEvent'&&x[1]==='Newsletter'));
 for(const action of ['view','start','submit','request_received'])assert.equal(events.filter(x=>x[2]===action).length,1,action);
 assert.ok(!JSON.stringify(events).includes('private-audit'));assert.ok(!events.some(x=>x[2]==='subscribed'));
 await browser.close();console.log('Reading UI, language alternates, placement, timeline and private signup funnel passed');
})().catch(e=>{console.error(e);process.exit(1)});
