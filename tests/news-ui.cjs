const {chromium}=require('playwright');
const assert=require('node:assert/strict');
(async()=>{
 const base=(process.env.SITE_URL||'http://127.0.0.1:8094').replace(/\/$/,'');
 const browser=await chromium.launch(process.env.CHROME_CHANNEL?{channel:process.env.CHROME_CHANNEL}:{});
 const page=await browser.newPage({viewport:{width:390,height:950}});
 const graph=()=>page.locator('script[type="application/ld+json"]').evaluateAll(es=>es.flatMap(e=>{const b=JSON.parse(e.textContent);return b['@graph']||[b]}));
 for(const [path,type,authorType] of [['/web/integracion-ia-14/','NewsArticle','Organization'],['/web/integracion-ia-1/','BlogPosting','Person']]){
  await page.goto(base+path,{waitUntil:'networkidle'});const nodes=await graph();
  const articles=nodes.filter(n=>['Article','BlogPosting','NewsArticle'].includes(n['@type']));
  assert.equal(articles.length,1,'Only one article schema provider');
  assert.equal(articles[0]['@type'],type);assert.equal(articles[0].author['@type'],authorType);
  assert.equal(articles[0].publisher['@id'],base+'/#organization');
  assert.ok(nodes.some(n=>n['@id']===base+'/#organization'&&n['@type']==='Organization'));
  assert.ok(!nodes.some(n=>n['@type']==='Person'&&n.name==='Juan Pax'));
  assert.equal(articles[0].headline,await page.locator('h1').innerText());
  if(type==='NewsArticle')assert.match(await page.locator('.single-header .post-date').innerText(),/\d{2}:\d{2}/);
 }
 await page.goto(base+'/author/juan/',{waitUntil:'networkidle'});
 assert.match(await page.locator('.author-profile .eyebrow').innerText(),/^Redacción de Datogedon$/i);
 assert.equal(await page.locator('.author-profile img.avatar').count(),0);
 const nodes=await graph();assert.ok(nodes.some(n=>n['@type']==='ProfilePage'&&n.mainEntity['@id']===base+'/author/juan/'));
 assert.ok(nodes.some(n=>n['@id']===base+'/author/juan/'&&n['@type']==='Organization'&&n.parentOrganization['@id']===base+'/#organization'));
 assert.ok(!nodes.some(n=>n['@type']==='Person'&&n.name==='Juan Pax'));
 const response=await page.request.get(base+'/news-sitemap.xml');assert.equal(response.status(),200);assert.match(response.headers()['content-type'],/(?:application|text)\/xml/);assert.match(response.headers()['cache-control'],/no-cache|no-store/);
 const xml=await response.text();assert.ok(xml.includes('<news:news>'));assert.ok(xml.includes('/web/integracion-ia-14/'));assert.ok(!xml.includes('/web/integracion-ia-1/'));
 const index=await page.request.get(base+'/sitemap.xml');assert.equal(index.status(),200);assert.ok((await index.text()).includes(base+'/news-sitemap.xml'),'Existing sitemap index includes news child');
 const robots=await page.request.get(base+'/robots.txt');assert.equal(((await robots.text()).match(/Sitemap:/g)||[]).length,2);
 await browser.close();console.log('News and blog schema, corporate byline, visible time, live XML, index integration and robots passed');
})().catch(e=>{console.error(e);process.exit(1)});
