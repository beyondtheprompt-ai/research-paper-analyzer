const pw=require('playwright');
const assert=require('node:assert/strict');
(async()=>{const browser=await pw.chromium.launch(process.env.PW_CHROMIUM ? {executablePath:process.env.PW_CHROMIUM} : {});
for(const [width,height,reducedMotion] of [[1440,900,'no-preference'],[390,844,'reduce']]){
const p=await browser.newPage({viewport:{width,height},reducedMotion});const requests=[],errors=[];
p.on('pageerror',e=>errors.push(e.message));p.on('request',r=>requests.push(r));
await p.goto('http://127.0.0.1:5218/workbench/');
await p.locator('#home-pdf').setInputFiles(process.env.FIELDNOTES_QA_PDF || __dirname+'/brief-fixture.pdf');
const go=p.getByRole('button',{name:'Generate reading brief',exact:true});
await go.waitFor();assert.equal(await go.isEnabled(),false);assert.equal(requests.filter(r=>r.method()==='POST').length,0);
await p.locator('#home-briefConsent').check();await go.click();
const section=p.locator('#home-liveBrief');await section.getByText('Reading brief ready.',{exact:true}).waitFor({timeout:12000});
assert.match(await section.innerText(),/18 percent/);assert.match(await section.innerText(),/Where the evidence stops/);
await section.getByRole('button',{name:'Inspect finding · Page 17',exact:true}).click();
await p.locator('#home-canvas[aria-label="Rendered page 17"]').waitFor({timeout:10000});
await p.locator('#home-readingView').click();
assert.match(await p.locator('#home-pageText').innerText(),/on the held-out dataset/);
const sent=requests.filter(r=>r.method()==='POST');assert.equal(sent.length,1);
assert.match(sent[0].url(),/\/api\/workbench\/brief$/);const body=sent[0].postDataJSON();
assert.equal(body.pages.length,17);assert.equal(body.consent,true);assert.deepEqual(Object.keys(body).sort(),['consent','pages']);
const ready=p.waitForEvent('download');
await section.getByRole('button',{name:'Download brief (.md)',exact:true}).click();
assert.equal((await ready).suggestedFilename(),'fieldnotes-reading-brief.md');
await p.getByRole('button',{name:'Close and clear PDF',exact:true}).click();
assert.equal(await section.isVisible(),false);assert.equal(await p.locator('#home-briefOutput').textContent(),'');assert.deepEqual(errors,[]);
console.log(width,'PASS: private workbench file stays local, opt-in sends only text, brief, page 17, reading view and clear (fixture provider)');await p.close();}
await browser.close();})().catch(e=>{console.error(e);process.exit(1)});
