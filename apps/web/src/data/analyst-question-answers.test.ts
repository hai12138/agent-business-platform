import {describe,expect,it} from 'vitest';
import type {AnalystTurn} from './analyst-contract';
import {analystAnswerMessage,analystAnswerText,analystQuestionSource,isAnalystReply,type AnalystQuestionSource} from './analyst-question-answers';

const source:AnalystQuestionSource={turnId:'a8960000-0000-4000-8000-000000000001',revision:7,items:[
 {id:'first',question:'谁可以申请？',options:[{id:'custom',label:'全体员工',description:'仅用于展示的说明'},{id:'b',label:'指定员工'}]},
 {id:'second',question:'需要哪些补充信息？',options:[]},
]};
const legacy={id:source.turnId,revision:7,status:'questions',questions:source.items.map(item=>item.question)} as AnalystTurn;
describe('question answer projection',()=>{
 it('retains legacy questions as custom input without fabricated options',()=>{
  expect(analystQuestionSource(legacy)).toEqual({...source,items:source.items.map((item,index)=>({...item,id:String(index+1),options:[]}))});
  expect(analystQuestionSource(undefined)).toBeUndefined();
  expect(analystQuestionSource({...legacy,status:'generating'})).toBeUndefined();
 });
 it('uses only the retained structured response',()=>{
  const turn={...legacy,execution_kind:'provider_execution',provider_result:{response:{kind:'questions',questions:legacy.questions,question_set:{schema_version:'analyst-question-set/1',items:source.items}}}} as AnalystTurn;
  expect(analystQuestionSource(turn)).toEqual(source);
  expect(analystQuestionSource({...turn,provider_result:null} as AnalystTurn)?.items.every(item=>item.options.length===0)).toBe(true);
 });
 it('sends ordered original numbers, source and actual labels, with no descriptions or question copies',()=>{
  const answers={second:{kind:'custom' as const,text:'  设备用途\n归还日期  '},first:{kind:'option' as const,id:'custom'}};
  const before=JSON.stringify({source,answers});
  expect(analystAnswerMessage(source,answers)).toEqual({ok:true,text:`回答问题（来源 ${source.turnId}，修订 7）\n1. 全体员工\n2.   设备用途\n归还日期  `});
  expect(JSON.stringify({source,answers})).toBe(before);
 });
 it('keeps provider IDs and custom text in distinct variants',()=>{
  expect(analystAnswerText(source.items[0],{kind:'option',id:'custom'})).toBe('全体员工');
  expect(analystAnswerText(source.items[0],{kind:'custom',text:'custom'})).toBe('custom');
 });
 it.each(['',' ','\t\n','\u2003\u3000'])('rejects blank custom input %j',text=>{
  expect(analystAnswerMessage(source,{first:{kind:'custom',text}})).toEqual({ok:false,error:'请先完成第 1 题。'});
 });
 it('rejects unanswered and invalid options without guessing or falling back',()=>{
  expect(analystAnswerMessage(source,{})).toMatchObject({ok:false});
  expect(analystAnswerMessage(source,{first:{kind:'option',id:'unknown'}})).toMatchObject({ok:false});
  expect(analystAnswerMessage(source,{first:{kind:'option',id:'b'}})).toEqual({ok:false,error:'请先完成第 2 题。'});
  expect(analystAnswerText(source.items[1],{kind:'option',id:'custom'})).toBeUndefined();
 });
 it('does not spend the message budget on twelve maximum length questions',()=>{
  const long={...source,items:Array.from({length:12},(_,i)=>({id:String(i),question:'问'.repeat(1000),options:[]}))};
  const answers=Object.fromEntries(long.items.map(item=>[item.id,{kind:'custom' as const,text:'同意'}]));
  const result=analystAnswerMessage(long,answers);
  expect(result.ok).toBe(true);
  if(result.ok){expect(result.text).toContain('12. 同意');expect(result.text).not.toContain('问'.repeat(1000));expect([...result.text].length).toBeLessThan(200);}
 });
 it('counts the complete serialized message in Unicode code points and never truncates',()=>{
  const one={...source,items:[source.items[1]]};
  const short=analystAnswerMessage(one,{second:{kind:'custom',text:'a'}});
  if(!short.ok)throw Error('fixture');
  const remaining=8000-[...short.text].length+1;
  const text='😀'.repeat(remaining);
  const exact=analystAnswerMessage(one,{second:{kind:'custom',text}});
  expect(exact.ok).toBe(true);
  if(exact.ok){expect([...exact.text]).toHaveLength(8000);expect(exact.text.endsWith(text)).toBe(true);}
  expect(analystAnswerMessage(one,{second:{kind:'custom',text:text+'x'}})).toEqual({ok:false,error:'回答合计超过 8000 字，请精简后再提交。'});
 });
});

describe('a reply from the light routing call',()=>{
 const reply={...legacy,execution_kind:'provider_execution',questions:['你好！请描述你要做的业务。'],provider_result:{response:{kind:'questions',questions:['你好！请描述你要做的业务。']},reply:true}} as unknown as AnalystTurn;
 it('is an assistant message, never a question card',()=>{
  expect(isAnalystReply(reply)).toBe(true);
  expect(analystQuestionSource(reply)).toBeUndefined();
 });
 it('leaves real questions alone',()=>{
  expect(isAnalystReply(legacy)).toBe(false);
  expect(isAnalystReply({...reply,provider_result:{...(reply as {provider_result:object}).provider_result,reply:undefined}} as unknown as AnalystTurn)).toBe(false);
  expect(isAnalystReply({...reply,status:'generating'} as AnalystTurn)).toBe(false);
  expect(isAnalystReply(undefined)).toBe(false);
 });
});
