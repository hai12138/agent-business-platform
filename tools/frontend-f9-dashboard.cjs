// Only browser-visible DOM and ordinary links; no application-state inspection.
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
async function main(){
 const browser=await chromium.launch({channel:'msedge',headless:true}),page=await browser.newPage({viewport:{width:1586,height:992}});
 const folder=path.resolve('.local/frontend-f9/dashboard');fs.mkdirSync(folder,{recursive:true});const errors=[];page.on('pageerror',error=>errors.push(error.message));
 try{
  await page.goto('http://127.0.0.1:5173/dashboard');await page.getByRole('heading',{name:'业务进展',exact:true}).waitFor();
  const main=await page.locator('.dashboard-main').boundingBox();assert.ok(Math.abs(main.height-462)<2,'D01 main row retains formal 462px height');
  const badges=await page.locator('.dashboard-todo>.badge').evaluateAll(nodes=>nodes.map(node=>node.getBoundingClientRect().height));assert.ok(badges.length>0&&badges.every(height=>height<=26),'todo badges do not stretch with text');
  assert.equal(await page.locator('.dashboard-business-footer').count(),3);assert.equal(await page.locator('.dashboard-runtime img').count(),3);
  const bottom=await page.locator('.dashboard-bottom').boundingBox();assert.ok(bottom.y+bottom.height<=992,'lower panels fit formal desktop viewport');
  assert.equal(await page.getByText(/82%|64%|91%/).count(),0);await page.screenshot({path:path.join(folder,'D01-desktop.png'),fullPage:true});console.log('PASS D01 dimensions, badges, footer facts, runtime icons and readiness');
  await page.locator('.dashboard-business').first().getByRole('link').click();await page.waitForURL('**/businesses/biz1');console.log('PASS D01 business link resolves stable record');
  await page.setViewportSize({width:390,height:844});await page.goto('http://127.0.0.1:5173/dashboard');await page.getByRole('heading',{name:'业务进展',exact:true}).waitFor();
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>window.innerWidth),false);await page.screenshot({path:path.join(folder,'D01-responsive.png'),fullPage:true});console.log('PASS responsive dashboard without horizontal overflow');
  assert.deepEqual(errors,[]);
 }finally{await browser.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
