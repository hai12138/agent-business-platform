import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {buildSilentRenewalApp,createSilentRenewalHarness} from './frontend-silent-renewal-harness.mjs';
import {createQuestionScenario} from './analyst-question-browser-fixture.mjs';

export async function openQuestions(app,options={}){
 const scenario=createQuestionScenario(options),h=await createSilentRenewalHarness(app,{scenario});
 try{
  await h.open('business');const page=h.page,card=page.getByRole('region',{name:'业务分析问题'});
  await page.locator('.analyst-question-card').waitFor();
  await page.getByRole('combobox',{name:'业务分析模型',exact:true}).selectOption(h.ids.model);
  await page.getByText('此模型仅有模拟验证证据；本次分析仍为模拟验证。',{exact:true}).waitFor({state:'attached'});
  return {h,scenario,page,card:page.locator('.analyst-question-card'),region:card};
 }catch(error){await h.close();throw error;}
}
export function assertClean(h){
 const snapshot=h.snapshot();assert.deepEqual(snapshot.errors,{page:0,console:0,route:0,clock:0});
 assert.deepEqual(snapshot.blocked,{external:0,unknown:0,websocket:0});
 assert.equal(snapshot.fixture.counts.rejected,0);assert.equal(snapshot.fixture.counts.unknown,0);assert.equal(snapshot.fixture.pendingHolds,0);
 return snapshot;
}
export async function basicQuestions(app){
 const {h,scenario,page,card}=await openQuestions(app);
 try{
  const before=h.snapshot().fixture.counts.businessWrites;
  assert.equal(await card.locator('input:checked').count(),0);
  await page.getByRole('textbox',{name:'补充说明',exact:true}).fill('普通输入保留（合成）');
  await card.getByRole('radio',{name:'全体员工 合成选项说明',exact:true}).check();
  await card.getByRole('button',{name:'下一题',exact:true}).click();
  await card.getByRole('textbox',{name:'第 2 题的回答',exact:true}).fill('保留记录（合成）');
  await card.getByRole('button',{name:'上一题',exact:true}).click();
  assert(await card.getByRole('radio',{name:'全体员工 合成选项说明',exact:true}).isChecked());
  await card.getByRole('button',{name:'下一题',exact:true}).click();
  assert.equal(await card.getByRole('textbox').inputValue(),'保留记录（合成）');
  await card.getByRole('button',{name:'查看汇总',exact:true}).click();
  assert.equal(h.snapshot().fixture.counts.businessWrites,before);assert.deepEqual(scenario.snapshot(),{messages:0,invokes:0,answerCodePoints:0,evidence:'synthetic_transport'});
  await card.getByRole('button',{name:'提交全部回答',exact:true}).click();
  await h.until(()=>scenario.snapshot().invokes===1);await card.getByText('这组问题已结束回答，以下内容仅供查看，不会重复发送。',{exact:true}).waitFor();
  scenario.assertSubmitted(`回答问题（来源 ${h.ids.turn}，修订 3）\n1. 全体员工\n2. 保留记录（合成）`);
  assert.equal(await page.getByRole('textbox',{name:'补充说明',exact:true}).inputValue(),'普通输入保留（合成）');
  assert.equal(await card.getByRole('button',{name:'提交全部回答',exact:true}).count(),0);
  const snapshot=assertClean(h);assert.equal(snapshot.fixture.counts.businessWrites,2);
  return {scenario:scenario.snapshot(),browser:snapshot.browser,playwright:snapshot.playwright,checks:['production App and decoder','no preselection','navigation zero writes','one message and one invoke','ordinary input retained','accepted set retired']};
 }finally{await h.close();assert.equal(h.context.pages().length,0);}
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 try{const app=await buildSilentRenewalApp();console.log(JSON.stringify({status:'PASS_WITH_LIMITATIONS',...await basicQuestions(app),build:app.summary},null,2));}
 catch(error){console.error(error);process.exitCode=1;}
}
