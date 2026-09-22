// Public browser QA for the frozen O01/O05 overview contracts.
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
async function main(){
 const browser=await chromium.launch({channel:'msedge',headless:true});const page=await browser.newPage({viewport:{width:1586,height:992},reducedMotion:'reduce'});page.setDefaultTimeout(10000);
 const dir=path.resolve('.local/frontend-f9/security-overview');fs.mkdirSync(dir,{recursive:true});const errors=[];page.on('pageerror',error=>errors.push(error.message));
 const shot=name=>page.screenshot({path:path.join(dir,name+'.png'),fullPage:true,animations:'disabled'});
 const close=async name=>{const dialog=page.getByRole('dialog',{name,exact:true});await dialog.waitFor();await dialog.getByRole('button',{name:'关闭',exact:true}).first().click();await dialog.waitFor({state:'hidden'});};
 try{
  await page.goto('http://127.0.0.1:5173/security/users');await page.getByRole('heading',{name:'用户',exact:true}).waitFor();
  const users=page.locator('.security-users-card');assert.equal(await page.locator('.security-overview-metrics>.card').count(),5);assert.deepEqual(await users.locator('th').allTextContents(),['姓名','手机号','部门','平台角色','业务角色','状态']);
  assert.equal(await users.locator('tbody tr').count(),4);assert.ok((await users.innerText()).includes('138****5678'));assert.ok(!(await users.innerText()).includes('13800005678'));assert.equal(await page.locator('.users-overview-grid>.card').count(),3);await shot('O01-overview');
  await page.getByLabel('搜索用户',{exact:true}).fill('产品部');assert.equal(await users.locator('tbody tr').count(),1);assert.match(await users.innerText(),/张三/);await page.getByLabel('搜索用户',{exact:true}).fill('财务部');assert.equal(await users.locator('tbody tr').count(),0);await page.getByLabel('搜索用户',{exact:true}).fill('');
  await page.getByLabel('用户状态',{exact:true}).selectOption('disabled');assert.equal(await users.locator('tbody tr').count(),1);assert.match(await users.innerText(),/赵六/);await page.getByLabel('用户状态',{exact:true}).selectOption('');
  console.log('PASS O01 five metrics, six masked columns, stable membership search and disabled history');
  await page.getByRole('button',{name:'新增用户',exact:true}).click();await close('新增平台用户');await page.getByRole('button',{name:'批量导入',exact:true}).click();await close('组织导入字段与差异');await page.getByRole('button',{name:'导入组织',exact:true}).click();await close('组织导入字段映射');await page.getByRole('button',{name:'批量赋角色',exact:true}).click();await close('批量分配角色');
  await page.getByRole('link',{name:'查看审计',exact:true}).click();await page.getByRole('heading',{name:'审计记录',exact:true}).waitFor();console.log('PASS O01 user, import, organization, role and audit CTA contracts');
  await page.goto('http://127.0.0.1:5173/security/organizations');await page.getByRole('heading',{name:'组织结构',exact:true}).waitFor();
  const members=page.locator('.organization-members-card');assert.equal(await page.locator('.security-overview-metrics>.card').count(),4);assert.equal(await page.locator('.organization-overview-grid>.card').count(),3);assert.match(await members.innerText(),/产品部/);assert.match(await members.innerText(),/张三/);assert.deepEqual(await members.locator('th').allTextContents(),['姓名','手机号','业务角色','状态','来源']);assert.equal(await members.locator('tbody tr').count(),1);await shot('O05-selected-unit');
  const tree=page.getByRole('group',{name:'组织结构树'});await tree.getByRole('button',{name:/采购部/}).click();assert.match(await members.innerText(),/李四/);assert.doesNotMatch(await members.locator('tbody').innerText(),/张三/);
  await tree.getByRole('button',{name:/示例企业/}).click();assert.equal(await members.locator('tbody tr').count(),2);assert.match(await members.innerText(),/含下级组织/);await shot('O05-root-descendants');
  await page.getByLabel('搜索组织名称或部门编码').fill('PROCUREMENT');assert.equal(await tree.getByRole('button').count(),2);await tree.getByRole('button',{name:/采购部/}).click();await page.getByLabel('搜索组织成员').fill('13900008821');assert.equal(await members.locator('tbody tr').count(),1);await page.getByLabel('搜索组织成员').fill('nonexistent');assert.equal(await members.locator('tbody tr').count(),0);await page.getByLabel('搜索组织成员').fill('');await page.getByLabel('搜索组织名称或部门编码').fill('');
  assert.match(await page.locator('.organization-import-card').innerText(),/暂无已记录的组织导入审计/);assert.match(await page.locator('.organization-import-card').innerText(),/未记录/);await page.getByRole('button',{name:'打开导入预览',exact:true}).click();await close('组织导入字段映射');await page.getByRole('button',{name:'导入组织',exact:true}).click();await close('组织导入字段映射');
  await page.getByRole('link',{name:'查看成员',exact:true}).click();await page.getByRole('heading',{name:'用户',exact:true}).waitFor();await page.getByRole('link',{name:'管理业务角色',exact:true}).click();await page.getByRole('heading',{name:'业务角色',exact:true}).waitFor();console.log('PASS O05 member unit, root descendants, code and phone search, unknown imports and unchanged actions');
  assert.deepEqual(errors,[]);console.log('PASS browser errors = 0');
 }catch(error){await shot('failure');throw error;}finally{await browser.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
