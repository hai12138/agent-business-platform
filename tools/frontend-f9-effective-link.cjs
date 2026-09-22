const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
async function main(){
 const browser=await chromium.launch({channel:'msedge',headless:true}),context=await browser.newContext({viewport:{width:1448,height:1086},reducedMotion:'reduce'}),page=await context.newPage();
 try{
  await page.goto('http://127.0.0.1:5173/agents/agent1/model-policy?effective=1');
  await page.getByRole('heading',{name:'生效模型策略',exact:true}).waitFor();
  await page.getByRole('columnheader',{name:'最终生效',exact:true}).waitFor();
  assert.equal(await page.getByRole('spinbutton').count(),0);
  console.log('PASS R10 existing route query opens readonly M13 effective projection');
 }finally{await context.close();await browser.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
