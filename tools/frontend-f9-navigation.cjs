// Uses the approved, existing browser runtime; no package installation.
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
async function main() {
  const browser=await chromium.launch({channel:'msedge',headless:true});
  const failures=[];
  try {
    const page=await browser.newPage({viewport:{width:1448,height:1086}});
    const check=async (name, fn)=>{try{await fn();console.log('PASS '+name);}catch(error){failures.push(name+': '+error.message);console.error('FAIL '+name);}};
    const goto=async route=>{await page.goto('http://127.0.0.1:5173'+route);await page.waitForLoadState('networkidle');};
    await check('requirement has no manual creation CTA',async()=>{await goto('/resources/requirements');assert.equal(await page.getByRole('button',{name:/新增知识需求|创建知识需求/}).count(),0);});
    await check('Business creation enters modeling instead of a generic record modal',async()=>{await goto('/businesses');assert.equal(await page.getByRole('button',{name:'新增业务中心',exact:true}).count(),0);await page.getByRole('link',{name:'创建业务',exact:true}).or(page.getByRole('button',{name:'创建业务',exact:true})).last().click();await page.getByRole('heading',{name:'业务分析助手',exact:true}).waitFor();assert.equal(new URL(page.url()).pathname,'/businesses/new');});
    for(const route of ['/releases/not-a-page','/businesses/biz1/not-a-tab','/agents/agent1/not-a-tab','/resources/users/u1','/settings/models/id/extra']) await check('unknown route rejected '+route,async()=>{await goto(route);assert.equal(await page.getByRole('heading',{name:'页面不存在',exact:true}).count(),1);});
    await check('no invented product sidebar destinations',async()=>{await goto('/resources/knowledge');const nav=page.getByRole('navigation',{name:'主导航'});assert.equal(await nav.getByRole('link',{name:/Plugin Registry|Asset Registry|Policy & Entitlement/}).count(),0);});
    await check('design system is not a product workspace action',async()=>{await goto('/dashboard');const menu=page.getByRole('button',{name:/工作空间/});if(await menu.count())await menu.click();assert.equal(await page.getByRole('button',{name:'设计系统',exact:true}).count(),0);});
    if(failures.length)throw new Error(failures.join('\n'));
  } finally {await browser.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
