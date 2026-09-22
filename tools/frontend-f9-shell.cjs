// Public browser operations only; use the preinstalled browser runtime.
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const fs=require('node:fs');const path=require('node:path');const assert=require('node:assert/strict');
async function main(){
  const browser=await chromium.launch({channel:'msedge',headless:true});const folder=path.resolve('.local/frontend-f9/shell');fs.mkdirSync(folder,{recursive:true});
  const page=await browser.newPage({viewport:{width:1586,height:992}});const errors=[];page.on('pageerror',error=>errors.push(error.message));const missing=[];page.on('response',response=>{if(response.status()>=400&&response.url().includes('/assets/'))missing.push(response.url());});
  const goto=async route=>{await page.goto('http://127.0.0.1:5173'+route);await page.waitForLoadState('networkidle');};
  const shot=async name=>{await page.screenshot({path:path.join(folder,name+'.png'),fullPage:true});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>window.innerWidth),false,'page overflow '+name);};
  try{
    await goto('/dashboard');await page.getByRole('heading',{name:'业务进展',exact:true}).waitFor();await page.getByRole('button',{name:'工作空间',exact:true}).getByText('张三',{exact:true}).waitFor();await shot('D01-dashboard');
    assert.equal(await page.locator('.dashboard-main>.card').count(),2);assert.equal(await page.locator('.dashboard-main>.stack').count(),1);assert.equal(await page.getByText(/82%|64%|91%/).count(),0);console.log('PASS D01 structure and evidence-based readiness');
    await page.setViewportSize({width:1448,height:1086});await goto('/login');await page.getByLabel(/^账号/).fill('not-a-user');await page.getByRole('button',{name:'登录并进入工作台',exact:true}).click();await page.getByRole('alert').waitFor();assert.equal(await page.getByLabel(/^账号/).inputValue(),'not-a-user');await shot('L02-login-failed');console.log('PASS generic login failure retains input');
    await page.getByRole('button',{name:'返回重新登录',exact:true}).click();await page.getByLabel(/^账号/).fill('lisi');await shot('L01-login');
    assert.equal(await page.getByLabel('密码',{exact:true}).getAttribute('readonly'),'');await page.getByRole('button',{name:'使用企业单点登录',exact:true}).click();await page.getByRole('dialog',{name:'企业单点登录',exact:true}).waitFor();await shot('L04-sso');
    await page.getByRole('button',{name:'查看认证失败',exact:true}).click();await page.getByRole('alert').waitFor();assert.equal(await page.getByLabel(/^账号/).inputValue(),'lisi');
    await page.getByRole('button',{name:'返回重新登录',exact:true}).click();await page.getByRole('button',{name:'登录并进入工作台',exact:true}).click();await page.getByRole('heading',{name:'业务进展',exact:true}).waitFor();assert.equal(new URL(page.url()).pathname,'/dashboard');console.log('PASS preview login persists selected stable actor and returns to D01');
    await goto('/security/platform-roles');assert.equal(await page.getByRole('button',{name:'新建平台角色',exact:true}).isEnabled(),false);console.log('PASS actor without independent role.manage grant is read-only');
    await goto('/login?state=expired');await page.getByRole('dialog',{name:'登录已过期'}).waitFor();await shot('L03-expired');await page.getByRole('button',{name:'退出当前会话',exact:true}).click();console.log('PASS expiry and explicit session exit');
    assert.deepEqual(errors,[]);assert.deepEqual(missing,[]);console.log('PASS no page errors, missing assets or page overflow');
  }finally{await browser.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
