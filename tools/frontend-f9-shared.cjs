// Public browser operations; the existing tool runtime supplies Playwright, never an install.
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');
async function main(){
 const browser=await chromium.launch({channel:'msedge',headless:true});const context=await browser.newContext({viewport:{width:1448,height:1086},reducedMotion:'reduce'});
 const folder=path.resolve('.local/frontend-f9/shared');fs.mkdirSync(folder,{recursive:true});const a=await context.newPage(),b=await context.newPage();const errors=[];for(const p of [a,b])p.on('pageerror',e=>errors.push(e.message));
 const goto=async(p,route)=>{await p.goto('http://127.0.0.1:5173'+route);await p.waitForLoadState('networkidle');};
 try{
  for(const p of [a,b]){await goto(p,'/security/identity-providers');await p.getByRole('button',{name:'编辑',exact:true}).first().click();await p.getByRole('dialog',{name:'编辑Identity Provider',exact:true}).waitFor();}
  const editA=a.getByRole('dialog',{name:'编辑Identity Provider',exact:true}),editB=b.getByRole('dialog',{name:'编辑Identity Provider',exact:true});
  await editA.getByLabel(/^名称/).fill('已保存的最新名称');await editB.getByLabel(/^名称/).fill('未保存的本地名称');
  await editA.getByRole('button',{name:'保存',exact:true}).click();await a.getByRole('dialog',{name:'操作反馈',exact:true}).waitFor();await a.screenshot({path:path.join(folder,'G01-success.png')});console.log('PASS G01 after actual repository success');
  await editB.getByRole('button',{name:'保存',exact:true}).click();const conflict=b.getByRole('dialog',{name:'Draft Revision 冲突',exact:true});await conflict.waitFor();await conflict.getByRole('button',{name:'比较版本差异',exact:true}).click();await conflict.getByText('已保存的最新名称',{exact:true}).waitFor();await b.screenshot({path:path.join(folder,'G02-conflict.png')});
  await conflict.getByRole('button',{name:'返回继续编辑',exact:true}).click();assert.equal(await editB.getByLabel(/^名称/).inputValue(),'未保存的本地名称');await editB.getByRole('button',{name:'取消',exact:true}).click();await b.getByRole('button',{name:'刷新',exact:true}).click();await b.getByRole('button',{name:'已保存的最新名称',exact:true}).waitFor();console.log('PASS G02 cross-tab stale save preserves both latest and unsaved input');
  await goto(b,'/conversation/agent-queued');await b.getByRole('textbox',{name:'消息',exact:true}).fill('我想申请采购');await b.getByRole('button',{name:'发送',exact:true}).click();const blocked=b.getByRole('dialog',{name:'Usage / Quota / Cost 限制',exact:true});await blocked.waitFor();await b.screenshot({path:path.join(folder,'G03-queue-timeout.png')});await blocked.getByRole('button',{name:'返回稍后重试',exact:true}).click();assert.equal(await b.getByRole('textbox',{name:'消息',exact:true}).inputValue(),'我想申请采购');assert.equal(await b.getByRole('button',{name:'确认提交申请',exact:true}).count(),0);console.log('PASS G03 no Action and original input preserved');
  assert.deepEqual(errors,[]);console.log('PASS shared feedback has no page errors');
 }finally{await browser.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
