import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {buildSilentRenewalApp,createSilentRenewalHarness} from './frontend-silent-renewal-harness.mjs';
import {createQuestionScenario} from './analyst-question-browser-fixture.mjs';
import {assertClean} from './frontend-analyst-question-browser.mjs';
const evidence=process.env.QUESTION_EVIDENCE_DIR;
assert(evidence&&path.isAbsolute(evidence)&&fs.statSync(evidence).isDirectory(),'explicit private evidence directory');
const results=[];
async function screenshot(page,name){
 const target=path.join(evidence,name+'.png');assert(!fs.existsSync(target),'preserve existing evidence');
 await page.clock.runFor(100);
 assert.equal(await page.locator('.topbar').count(),1,'one actual application shell');
 await new Promise(resolve=>setTimeout(resolve,100));
 await page.screenshot({path:target,fullPage:false,animations:'disabled'});
}
async function noOverflow(page,card){
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1),'page fits viewport');
 assert(await card.evaluate(node=>node.scrollWidth<=node.clientWidth+1),'card wraps all text');
}
async function openViewport(app,options={},viewport={width:1448,height:1086}){
 const scenario=createQuestionScenario(options),h=await createSilentRenewalHarness(app,{scenario});
 try{
  await h.page.setViewportSize(viewport);await h.open('business');const page=h.page,card=page.locator('.analyst-question-card');await card.waitFor();
  await page.getByRole('combobox',{name:'业务分析模型',exact:true}).selectOption(h.ids.model);
  await page.getByText('此模型仅有模拟验证证据；本次分析仍为模拟验证。',{exact:true}).waitFor({state:'attached'});
  return {h,scenario,page,card};
 }catch(error){await h.close();throw error;}
}
async function keyboard(app){
 const {h,page,card,scenario}=await openViewport(app);
 try{
  assert.equal(await card.locator(':checked').count(),0);
  const first=card.getByRole('radio').first();await first.focus();await page.keyboard.press('Space');assert(await first.isChecked());
  await page.keyboard.press('ArrowDown');assert(await card.getByRole('radio',{name:'指定员工',exact:true}).isChecked());
  const other=card.getByRole('radio',{name:'其他（自行填写）',exact:true});await other.focus();await page.keyboard.press('Space');
  const answer=card.getByRole('textbox');await answer.fill('自定义（合成）');await answer.press('End');await answer.press('Enter');await answer.press('X');
  assert.equal(await answer.inputValue(),'自定义（合成）\nX');assert.equal(scenario.snapshot().messages,0);
  await noOverflow(page,card);await screenshot(page,'desktop-question');
  await card.getByRole('button',{name:'下一题',exact:true}).focus();await page.keyboard.press('Enter');
  assert(await card.locator('h3').evaluate(node=>node===document.activeElement),'navigation focuses current question');
  await card.getByRole('textbox').fill('第二题（合成）');await card.getByRole('button',{name:'查看汇总',exact:true}).click();
  await card.getByRole('button',{name:'修改第 1 题',exact:true}).click();assert.equal(await card.getByRole('textbox').inputValue(),'自定义（合成）\nX');
  await page.getByRole('textbox',{name:'补充说明',exact:true}).fill('续期也要保留（合成）');
  const node=await card.getByRole('textbox').elementHandle(),before=h.snapshot().fixture.counts.refreshes;
  await h.advance(300000);assert(h.snapshot().fixture.counts.refreshes>before,'normal same-Human refresh');
  assert(await node.evaluate(element=>element.isConnected&&element.value==='自定义（合成）\nX'),'same answer DOM survives renewal');
  assert.equal(await page.getByRole('textbox',{name:'补充说明',exact:true}).inputValue(),'续期也要保留（合成）');
  await noOverflow(page,card);await screenshot(page,'desktop-renewed-question');
  await card.getByRole('button',{name:'下一题',exact:true}).click();await card.getByRole('button',{name:'查看汇总',exact:true}).click();
  assert.equal(h.snapshot().fixture.counts.businessWrites,0);await card.getByRole('button',{name:'提交全部回答',exact:true}).scrollIntoViewIfNeeded();await screenshot(page,'desktop-summary');
  await card.getByRole('button',{name:'提交全部回答',exact:true}).dblclick();await h.until(()=>scenario.snapshot().invokes===1);
  scenario.assertSubmitted(`回答问题（来源 ${h.ids.turn}，修订 3）\n1. 自定义（合成）\nX\n2. 第二题（合成）`);
  assert.equal(h.snapshot().fixture.counts.businessWrites,2);assertClean(h);
  results.push({case:'keyboard-other-review-renewal-double-click',status:'PASS',...scenario.snapshot()});
 }finally{await h.close();}
}
async function longQuestions(app){
 const {h,page,card,scenario}=await openViewport(app,{long:true},{width:390,height:844});
 try{
  assert(scenario.items.every(item=>[...item.question].length===1000));assert.equal(scenario.items[0].options[0].label.length,160);assert.equal(scenario.items[0].options[0].description.length,500);
  await noOverflow(page,card);await card.locator('h3').evaluate(node=>node.scrollIntoView({block:'start'}));await screenshot(page,'narrow-long-question');
  for(let i=0;i<12;i++){
   if(i===1)await card.getByRole('textbox').fill('自由回答');else await card.getByRole('radio',{name:'指定员工',exact:true}).check();
   await card.getByRole('button',{name:i===11?'查看汇总':'下一题',exact:true}).click();
  }
  assert.equal(await card.locator('ol li').count(),12);assert.equal(await card.locator('ol li strong').nth(11).textContent(),scenario.items[11].question);
  assert.equal(h.snapshot().fixture.counts.businessWrites,0);assert(await card.getByRole('button',{name:'提交全部回答',exact:true}).isEnabled());
  await noOverflow(page,card);await card.getByRole('button',{name:'提交全部回答',exact:true}).scrollIntoViewIfNeeded();await screenshot(page,'narrow-long-summary');
  await card.getByRole('button',{name:'提交全部回答',exact:true}).click();await h.until(()=>scenario.snapshot().invokes===1);
  const expected=scenario.items.map((_,i)=>`${i+1}. ${i===1?'自由回答':'指定员工'}`).join('\n');
  scenario.assertSubmitted(`回答问题（来源 ${h.ids.turn}，修订 3）\n${expected}`);assert(scenario.snapshot().answerCodePoints<200);assertClean(h);
  results.push({case:'twelve-full-length-questions-and-narrow-wrap',status:'PASS',...scenario.snapshot()});
 }finally{await h.close();}
}
async function legacyAndBounds(app){
 const {h,page,card,scenario}=await openViewport(app,{legacy:true},{width:390,height:844});
 try{
  await noOverflow(page,card);await screenshot(page,'narrow-question');
  assert.equal(await card.getByRole('radio').count(),0);await card.getByRole('textbox').fill('　\n ');
  await card.getByRole('button',{name:'下一题',exact:true}).click();await card.getByRole('textbox').fill('旧题自由回答');
  await card.getByRole('button',{name:'查看汇总',exact:true}).click();assert(await card.getByRole('button',{name:'提交全部回答',exact:true}).isDisabled());
  await card.getByRole('button',{name:'修改第 1 题',exact:true}).click();await card.getByRole('textbox').fill('😀'.repeat(8000));
  await card.getByRole('button',{name:'下一题',exact:true}).click();await card.getByRole('button',{name:'查看汇总',exact:true}).click();
  await card.getByText('回答合计超过 8000 字，请精简后再提交。',{exact:true}).waitFor();assert(await card.getByRole('button',{name:'提交全部回答',exact:true}).isDisabled());
  await card.getByRole('button',{name:'修改第 1 题',exact:true}).click();assert.equal([...(await card.getByRole('textbox').inputValue())].length,8000,'no truncation');
  await card.getByRole('textbox').fill('旧题答复');await card.getByRole('button',{name:'下一题',exact:true}).click();await card.getByRole('button',{name:'查看汇总',exact:true}).click();
  assert.equal(h.snapshot().fixture.counts.businessWrites,0);await card.getByRole('button',{name:'提交全部回答',exact:true}).scrollIntoViewIfNeeded();await screenshot(page,'narrow-summary');
  await card.getByRole('button',{name:'提交全部回答',exact:true}).click();await h.until(()=>scenario.snapshot().invokes===1);
  scenario.assertSubmitted(`回答问题（来源 ${h.ids.turn}，修订 1）\n1. 旧题答复\n2. 旧题自由回答`);assertClean(h);
  results.push({case:'legacy-free-input-blank-and-Unicode-budget',status:'PASS',...scenario.snapshot()});
 }finally{await h.close();}
}
try{
 const app=await buildSilentRenewalApp();await keyboard(app);await longQuestions(app);await legacyAndBounds(app);
 const result={status:'PASS_WITH_LIMITATIONS',cases:results,build:app.summary,realSupplierCalls:0,humanVisualApproval:false};
 fs.writeFileSync(path.join(evidence,'result.json'),JSON.stringify(result,null,2)+'\n',{flag:'wx',mode:0o600});console.log(JSON.stringify({status:result.status,cases:results}));
}catch(error){console.error(error);process.exitCode=1;}
