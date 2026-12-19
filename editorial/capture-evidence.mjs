// Capture a cited public source in a fresh browser, never a signed-in profile.
import {createRequire} from 'node:module';
import {mkdir,mkdtemp,readFile,rm,writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {execFileSync} from 'node:child_process';
import {resolve,dirname,join,relative,isAbsolute} from 'node:path';
import {homedir} from 'node:os';
import {lookup} from 'node:dns/promises';
import {BlockList} from 'node:net';
import {createHash} from 'node:crypto';

const args={};
for(let i=2;i<process.argv.length;i+=2){if(!process.argv[i].startsWith('--')||!process.argv[i+1])throw Error('Use --name value arguments');args[process.argv[i].slice(2)]=process.argv[i+1];}
for(const key of ['url','output','credit','modules-root'])if(!args[key])throw Error('Missing --'+key);
if(args.credit.length>65)throw Error('Use a short visible credit');
const root=join(homedir(),'claude-activity-audit/videos/evidence'),output=resolve(args.output),rel=relative(root,output);
if(rel.startsWith('..')||isAbsolute(rel)||!output.endsWith('.png'))throw Error('Output must be a PNG inside the public evidence directory');
const blocked=new BlockList();
for(const [ip,bits] of [['0.0.0.0',8],['10.0.0.0',8],['100.64.0.0',10],['127.0.0.0',8],['169.254.0.0',16],['172.16.0.0',12],['192.168.0.0',16],['224.0.0.0',4],['240.0.0.0',4]])blocked.addSubnet(ip,bits,'ipv4');
for(const [ip,bits] of [['::',128],['::1',128],['fc00::',7],['fe80::',10],['ff00::',8]])blocked.addSubnet(ip,bits,'ipv6');
const hosts=new Map();
async function publicUrl(value){
 const u=new URL(value);
 if(u.protocol!=='https:'||u.username||u.password||u.port&&u.port!=='443'||u.hostname.endsWith('.local')||u.hostname.endsWith('.localhost'))throw Error('Use a public HTTPS source');
 const host=u.hostname.replace(/^\[|\]$/g,'');
 if(!hosts.has(host))hosts.set(host,lookup(host,{all:true}).then(values=>values.length>0&&values.every(v=>!blocked.check(v.address,v.family===6?'ipv6':'ipv4'))));
 if(!await hosts.get(host))throw Error('Private-network source is not allowed');
 return u;
}
await publicUrl(args.url);if(args['image-url'])await publicUrl(args['image-url']);
const require=createRequire(join(resolve(args['modules-root']),'..','package.json'));
const {chromium}=require('playwright');
const options={headless:true};
if(process.platform==='darwin')options.executablePath='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const number=(name,fallback,min,max)=>{const v=Number(args[name]??fallback);if(!Number.isFinite(v)||v<min||v>max)throw Error(`--${name} must be between ${min} and ${max}`);return v;};
const scroll=args['scroll-to'];
// Narrow, dense captures keep source text legible inside a vertical video.
const width=scroll?624:number('width',900,360,1280),scale=scroll?1.5:number('scale',1,1,3);
const phrases=(args.highlight||'').split('||').map(v=>v.trim()).filter(Boolean);
if(phrases.some(v=>v.length<8||v.length>300))throw Error('Each highlighted phrase must be an exact source excerpt of 8–300 characters');
if(scroll&&(args['image-url']||phrases.length))throw Error('--scroll-to records the page alone; capture highlights separately');
// Floating consent notices cover the cited text. Only fixed or dialog layers are hidden, never the page content.
const hideOverlays=()=>{
 for(const e of document.querySelectorAll('[id^="onetrust"],[id*="cookie" i],[class*="cookie" i],[id*="consent" i],[class*="consent" i],[aria-label*="cookie" i]')){
  if(e===document.body||e===document.documentElement||e.querySelector('main,article,h1'))continue;
  const position=getComputedStyle(e).position;
  if(position==='fixed'||position==='sticky'||e.id.startsWith('onetrust')||e.getAttribute('role')==='dialog')e.style.setProperty('display','none','important');
 }
};
/* Finds the block that holds the phrases and the line boxes of each one, relative to the capture box.
   A short paragraph grows with whole neighbouring blocks so the excerpt keeps readable context. */
const locate=([needles,selector])=>{
 // Compare as a reader would: spacing, curly quotes, dash style and case do not matter.
 const squash=v=>{
  let out='';const map=[];let gap=true;
  for(let i=0;i<v.length;i++){
   let c=v[i];
   if(/[\s ​]/.test(c)){if(!gap){out+=' ';map.push(i);gap=true;}continue;}
   if('‘’'.includes(c))c="'";else if('“”'.includes(c))c='"';else if('–—'.includes(c))c='-';
   const lower=c.toLowerCase();out+=lower.length===1?lower:c;map.push(i);gap=false;
  }
  return {out,map};
 };
 const find=(root,needle)=>{
  // Only rendered text: metadata, scripts and hidden copies of the article are not what the reader sees.
  const shown=n=>{const e=n.parentElement;return e&&!['SCRIPT','STYLE','NOSCRIPT','TEMPLATE'].includes(e.tagName)&&e.checkVisibility()?NodeFilter.FILTER_ACCEPT:NodeFilter.FILTER_REJECT;};
  const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT,shown);let full='';const nodes=[];
  while(walker.nextNode()){nodes.push([walker.currentNode,full.length]);full+=walker.currentNode.textContent;}
  const text=squash(full),wanted=squash(needle).out.trim(),at=text.out.indexOf(wanted);if(at<0||!wanted)return null;
  const point=o=>{for(let k=nodes.length-1;k>=0;k--)if(nodes[k][1]<=o)return [nodes[k][0],o-nodes[k][1]];};
  // The end stays in the node of the last matched character, so the range never leaks into the next paragraph.
  const first=point(text.map[at]),last=point(text.map[at+wanted.length-1]);
  const range=document.createRange();range.setStart(first[0],first[1]);range.setEnd(last[0],last[1]+1);return range;
 };
 let block=selector?document.querySelector(selector):null;
 if(selector&&!block)return {missing:selector};
 if(!block){
  const first=find(document.body,needles[0]);if(!first)return {missing:needles[0]};
  block=first.commonAncestorContainer;if(block.nodeType!==1)block=block.parentElement;
  while(block.parentElement&&block!==document.body&&['inline','inline-block','contents'].includes(getComputedStyle(block).display))block=block.parentElement;
 }
 const base=block.getBoundingClientRect();let top=base.top,bottom=base.bottom;
 if(!selector){
  const skip=(e,side)=>{while(e&&e.getBoundingClientRect().height<1)e=e[side];return e;};
  let before=skip(block.previousElementSibling,'previousElementSibling'),after=skip(block.nextElementSibling,'nextElementSibling');
  for(let turn=0;bottom-top<160&&(before||after)&&turn<6;turn++){
   const e=(turn%2?before:after)||after||before,r=e.getBoundingClientRect();
   if(r.height>360)break;
   top=Math.min(top,r.top);bottom=Math.max(bottom,r.bottom);
   if(e===after)after=skip(after.nextElementSibling,'nextElementSibling');else before=skip(before.previousElementSibling,'previousElementSibling');
  }
 }
 const found={};
 for(const needle of needles){
  const range=find(block,needle);if(!range)return {missing:needle,sameBlock:needle!==needles[0]};
  found[needle]=[...range.getClientRects()].filter(q=>q.width>2&&q.height>2).map(q=>({x:(q.x-base.x)/base.width,y:(q.y-top)/base.width,w:q.width/base.width,h:q.height/base.width}));
 }
 // Laid out is not painted: pages fade paragraphs in on scroll and keep footnotes folded.
 let opacity=1;for(let e=block;e&&e!==document.documentElement;e=e.parentElement)opacity*=Number(getComputedStyle(e).opacity);
 const shown=opacity>.97&&block.checkVisibility({visibilityProperty:true,contentVisibilityAuto:true});
 return {found,shown,box:{x:base.x+scrollX,top:top+scrollY,width:base.width,height:bottom-top}};
};
const browser=await chromium.launch(options);
try{
 const context=await browser.newContext({viewport:{width,height:scroll?667:phrases.length?1000:800},deviceScaleFactor:scale,serviceWorkers:'block',acceptDownloads:false});
 await context.route('**/*',async route=>{try{await publicUrl(route.request().url());await route.continue();}catch{await route.abort();}});
 const page=await context.newPage();
 await page.goto(args['image-url']||args.url,{waitUntil:'domcontentloaded',timeout:30000});
 await Promise.race([page.evaluate(()=>document.fonts.ready),new Promise(r=>setTimeout(r,2500))]);
 if(/verify you are human|access denied|just a moment|captcha/i.test((await page.title())))throw Error('Source requires interactive access; choose another source');
 if(!args['image-url'])await page.addStyleTag({content:'html{scroll-behavior:auto!important}'});
 // Some sites keep the body hidden until their scripts finish; measure only what is painted.
 const painted=async needles=>{
  let result;
  for(let attempt=0;attempt<24;attempt++){
   result=await page.evaluate(locate,needles);
   if(!result.missing)return result;
   await page.waitForTimeout(500);
  }
  return result;
 };
 await mkdir(dirname(output),{recursive:true});
 const digest=async file=>createHash('sha256').update(await readFile(file)).digest('hex');
 let metadata;
 if(scroll){
  // Own recording of the cited page: deterministic frames, no audio, nothing downloaded from the source.
  await page.evaluate(hideOverlays);
  await page.evaluate(async()=>{for(let y=0;y<Math.min(document.body.scrollHeight,12000);y+=500){scrollTo(0,y);await new Promise(r=>setTimeout(r,200));}scrollTo(0,0);});
  const target=await painted([[scroll],null]);if(target.missing)throw Error('Scroll target text is not on the page: '+target.missing.slice(0,60));
  const from=await page.evaluate(()=>{const h=document.querySelector('main h1,article h1,h1');return h?Math.max(0,h.getBoundingClientRect().top+scrollY-110):0;});
  const to=Math.max(0,target.box.top-250);
  if(to-from<300||to-from>12000)throw Error('The text is already visible or too far down; use a normal capture');
  const frames=await mkdtemp(join(tmpdir(),'evidence-scroll-')),clip=output.replace(/\.png$/,'.mp4');
  try{
   const fps=30,hold=.8,move=4.4,total=8,count=total*fps;
   for(let i=0;i<count;i++){
    const u=Math.min(1,Math.max(0,(i/fps-hold)/move)),e=u<.5?2*u*u:1-Math.pow(-2*u+2,2)/2;
    await page.evaluate(y=>scrollTo(0,y),Math.round(from+(to-from)*e));
    await page.screenshot({path:join(frames,`f${String(i).padStart(4,'0')}.jpg`),type:'jpeg',quality:92,timeout:15000});
   }
   await page.screenshot({path:output,timeout:15000});
   execFileSync('ffmpeg',['-hide_banner','-loglevel','error','-y','-framerate',String(fps),'-i',join(frames,'f%04d.jpg'),'-vf','scale=936:1000,format=yuv420p','-c:v','libx264','-preset','medium','-crf','18','-movflags','+faststart',clip],{timeout:120000});
   metadata={asset:output,sha256:await digest(output),source_url:args.url,asset_url:null,credit:args.credit,kind:'screenshot',captured_at:new Date().toISOString(),
    clip,clip_sha256:await digest(clip),clip_seconds:total,clip_size:[936,1000],scroll:{from,to,text:scroll},own_recording:true,fresh_unsigned_browser:true};
  }finally{await rm(frames,{recursive:true,force:true});}
 }else{
  const zoom=Number(args.zoom||1);if(!Number.isFinite(zoom)||zoom<1||zoom>2)throw Error('Zoom must be between 1 and 2');
  if(!args['image-url']){await page.evaluate(z=>document.body.style.zoom=String(z),zoom);await page.evaluate(hideOverlays);}
  let highlights=null,crop=null;const selector=args.selector||(args['image-url']?'img':'main');
  const limits=(w,h,low)=>{if(!(w>=240&&h>=low&&w*h<=16_000_000))throw Error('Choose a readable source excerpt, not a tiny label or an entire long page');if(w>1600)throw Error('Choose a narrower source fragment');};
  const wanted=Number(args.height||540);if(!Number.isFinite(wanted)||wanted<80||wanted>800)throw Error('Use an excerpt height between 80 and 800 pixels');
  if(phrases.length&&!args['image-url']){
   let located=await painted([phrases,args.selector||null]);
   if(located.missing)throw Error((located.sameBlock?'Every phrase must be in the same paragraph as the first one; capture this one separately: ':'Not found in the source as written: ')+located.missing.slice(0,60));
   const box=located.box,height=Math.min(box.height,wanted);limits(box.width,height,40);
   // Leave room above the excerpt so a sticky header does not cover it.
   await page.evaluate(y=>scrollTo(0,y),Math.max(0,box.top-120));
   // Scrolling reveals lazy content and moves the excerpt: follow it until it is painted and still.
   for(let turn=0;turn<10;turn++){
    await page.waitForTimeout(400);
    const again=await page.evaluate(locate,[phrases,args.selector||null]);
    if(again.missing)break;
    const still=Math.abs(again.box.top-located.box.top)<1&&Math.abs(again.box.height-located.box.height)<1;
    located=again;
    if(still&&again.shown)break;
    await page.evaluate(y=>scrollTo(0,y),Math.max(0,again.box.top-120));
   }
   if(!located.shown){
    // A folded footnote or accordion: open it the way a reader would, through its own toggle.
    const opened=await page.evaluate(needle=>{
     const walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let node,hit=null;const key=needle.slice(0,24).toLowerCase();
     while((node=walker.nextNode()))if(node.textContent.toLowerCase().includes(key)){hit=node.parentElement;break;}
     let done=false;
     for(let e=hit;e&&e!==document.body;e=e.parentElement){
      if(e.tagName==='DETAILS'&&!e.open){e.open=true;done=true;}
      const toggle=e.id&&document.querySelector(`[aria-controls="${CSS.escape(e.id)}"][aria-expanded="false"]`);
      if(toggle){toggle.click();done=true;}
     }
     return done;
    },phrases[0]);
    for(let turn=0;opened&&turn<10;turn++){
     await page.waitForTimeout(400);
     const again=await page.evaluate(locate,[phrases,args.selector||null]);
     if(again.missing)break;
     const still=Math.abs(again.box.top-located.box.top)<1&&Math.abs(again.box.height-located.box.height)<1;
     located=again;
     if(still&&again.shown)break;
     await page.evaluate(y=>scrollTo(0,y),Math.max(0,again.box.top-120));
    }
   }
   if(!located.shown)throw Error('Not found in the source as written: the page keeps this text hidden until a reader opens it: '+phrases[0].slice(0,60));
   box.top=located.box.top;box.x=located.box.x;
   const offset=await page.evaluate(()=>({x:scrollX,y:scrollY}));
   crop={x:Math.max(0,box.x-offset.x),y:box.top-offset.y,width:box.width,height};
   await page.screenshot({path:output,clip:crop,timeout:15000});
   // Pixel boxes inside the saved PNG; a phrase below the crop cannot be shown.
   const px=box.width*scale,limit=height*scale;highlights={};
   for(const [phrase,rects] of Object.entries(located.found)){
    const boxes=rects.map(r=>({x:Math.round(r.x*px),y:Math.round(r.y*px),w:Math.round(r.w*px),h:Math.round(r.h*px)})).filter(r=>r.y>=0&&r.y+r.h<=limit+2&&r.x>=-2&&r.x+r.w<=px+2);
    if(!boxes.length||boxes.length<rects.length)throw Error('The highlighted text falls outside the capture; raise --height or pick a closer --selector: '+phrase.slice(0,60));
    // Links and emphasis split a line into several boxes; keep one box per text line.
    const lines=[];
    for(const box of boxes){
     const line=lines.find(l=>Math.abs(l.y-box.y)<box.h*.5);
     if(!line){lines.push(box);continue;}
     const right=Math.max(line.x+line.w,box.x+box.w),bottom=Math.max(line.y+line.h,box.y+box.h);
     line.x=Math.min(line.x,box.x);line.y=Math.min(line.y,box.y);line.w=right-line.x;line.h=bottom-line.y;
    }
    highlights[phrase]=lines;
   }
  }else{
   const element=page.locator(selector).first();
   await element.waitFor({state:'visible',timeout:10000});
   // A loader or an empty shell is not evidence: wait for real content, then give up.
   let filled=false;
   for(let i=0;i<16&&!filled;i++){
    filled=await element.evaluate(e=>e.tagName==='IMG'||(e.innerText||'').trim().length>=80||[...e.querySelectorAll('img')].some(i=>i.naturalWidth>200));
    if(!filled)await page.waitForTimeout(500);
   }
   if(!filled)throw Error('Source shows no content to an automated browser; choose another source');
   const box=await element.boundingBox();
   if(!box)throw Error('Choose a readable source excerpt, not a tiny label or an entire long page');
   limits(box.width,box.height,80);
   if(args['image-url'])await element.screenshot({path:output,timeout:15000});
   else{
    await element.scrollIntoViewIfNeeded();const rect=await element.boundingBox();
    crop={x:Math.max(0,rect.x),y:Math.max(0,rect.y),width:rect.width,height:Math.min(rect.height,wanted)};
    await page.screenshot({path:output,clip:crop,timeout:15000});
   }
  }
  metadata={asset:output,sha256:await digest(output),source_url:args.url,asset_url:args['image-url']||null,
   credit:args.credit,kind:args['image-url']?'source_image':'screenshot',captured_at:new Date().toISOString(),selector,crop,zoom:args['image-url']?1:zoom,scale,highlights,fresh_unsigned_browser:true};
 }
 await writeFile(output+'.json',JSON.stringify(metadata,null,2)+'\n',{mode:0o600});process.stdout.write(JSON.stringify(metadata)+'\n');
}finally{await browser.close();}
