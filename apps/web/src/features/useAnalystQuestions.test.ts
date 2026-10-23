import {beforeEach,expect,it,vi} from 'vitest';
import type {AnalystTurn} from '../data/analyst-contract';
import {useAnalystQuestions} from './useAnalystQuestions';
const h=vi.hoisted(()=>({slots:[] as unknown[],cursor:0,dirty:false}));
vi.mock('react',()=>({
 useState:(initial:unknown)=>{
  const i=h.cursor++;if(!(i in h.slots))h.slots[i]=typeof initial==='function'?initial():initial;
  return [h.slots[i],(next:unknown)=>{h.slots[i]=typeof next==='function'?next(h.slots[i]):next;h.dirty=true;}];
 },
 useRef:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]={current:initial};return h.slots[i];},
}));
const questions=(id='turn-one',revision=3)=>({id,revision,status:'questions',questions:['谁负责？','还有什么要求？']} as AnalystTurn);
let scope:string,turn:AnalystTurn|undefined;
function render(){
 let value!:ReturnType<typeof useAnalystQuestions>;
 for(let attempt=0;attempt<5;attempt++){h.cursor=0;h.dirty=false;value=useAnalystQuestions(scope,turn);if(!h.dirty)return value;}
 throw Error('unstable parent state');
}
beforeEach(()=>{h.slots=[];h.cursor=0;h.dirty=false;scope='human-one:conversation-one';turn=questions();});
it('starts unanswered and preserves all answers through question and summary navigation',()=>{
 let view=render();expect(view.answered).toBe(0);expect(view.draft?.answers).toEqual({});
 view.answer('1',{kind:'custom',text:'负责人甲'});view.show(1);view=render();
 expect(view.draft?.page).toBe(1);expect(view.answered).toBe(1);
 view.answer('2',{kind:'custom',text:'保留记录'});view.show(2);view=render();
 expect(view.message).toEqual({ok:true,text:'回答问题（来源 turn-one，修订 3）\n1. 负责人甲\n2. 保留记录'});
 view.show(0);view=render();expect(view.draft?.answers['1']).toEqual({kind:'custom',text:'负责人甲'});
 expect(view.answered).toBe(2);expect(view.current()).toBe(true);
});
it('retains answers on read-only object replacement, temporary absence and same-session renewal',()=>{
 render().answer('1',{kind:'custom',text:'待补充'});
 const source=render().draft?.source;
 turn=structuredClone(questions());expect(render().draft?.source).toBe(source);
 turn=undefined;expect(render().draft?.answers['1']).toEqual({kind:'custom',text:'待补充'});
 turn=questions();expect(render().draft?.source).toBe(source);expect(render().current()).toBe(true);
});
it.each(['accepted','generating','failed','cancelled','proposal'] as const)('retires on confirmed %s even if the caller later reports incomplete UI success',status=>{
 render().answer('1',{kind:'custom',text:'已发送原文'});const old=render();
 turn={...questions('next-turn'),status} as AnalystTurn;
 let view=render();expect(view.draft?.retired).toBe(true);expect(old.current()).toBe(false);
 old.answer('1',{kind:'custom',text:'晚回调不得覆盖'});view=render();
 expect(view.draft?.answers['1']).toEqual({kind:'custom',text:'已发送原文'});
 turn=questions();expect(render().draft?.retired).toBe(true);expect(render().current()).toBe(false);
 view.show(2);expect(render().draft?.page).toBe(2);
});
it('keeps unknown acceptance inspectable until an exact accepted turn is observed',()=>{
 render().answer('1',{kind:'custom',text:'结果未知'});
 turn=structuredClone(questions());expect(render().draft?.retired).toBe(false);
 expect(render().draft?.answers['1']).toEqual({kind:'custom',text:'结果未知'});
 // The original interview hook owns unknown-write blocking; no success is invented here.
 turn={...questions('confirmed-readback'),status:'generating'} as AnalystTurn;
 expect(render().draft?.retired).toBe(true);
});
it('starts the next set empty and prevents old history from reopening it',()=>{
 render().answer('1',{kind:'custom',text:'上一组答案'});const old=render();
 turn=questions('turn-two');let view=render();expect(view.draft?.answers).toEqual({});
 view.answer('1',{kind:'custom',text:'新一组答案'});turn=questions();view=render();
 expect(view.draft?.source.turnId).toBe('turn-two');expect(view.draft?.answers['1']).toEqual({kind:'custom',text:'新一组答案'});
 old.show(2);old.answer('1',{kind:'custom',text:'晚回调'});expect(render().draft?.page).toBe(0);
});
it.each(['human-two:conversation-one','human-one:conversation-two'])('clears on scope change to %s and isolates ABA callbacks',next=>{
 render().answer('1',{kind:'custom',text:'私有答案'});const old=render();
 scope=next;expect(render().draft?.answers).toEqual({});scope='human-one:conversation-one';
 expect(render().draft?.answers).toEqual({});old.answer('1',{kind:'custom',text:'晚回调'});
 expect(old.current()).toBe(false);expect(render().draft?.answers).toEqual({});
});
it('replaces a changed source revision and rejects out-of-range navigation and unknown IDs',()=>{
 render().answer('1',{kind:'custom',text:'旧修订'});turn=questions('turn-one',4);
 const view=render();expect(view.draft?.source.revision).toBe(4);expect(view.draft?.answers).toEqual({});
 for(const page of [-1,3,0.5,NaN])view.show(page);view.answer('__proto__',{kind:'custom',text:'invalid'});
 expect(render().draft?.page).toBe(0);expect(render().draft?.answers).toEqual({});
});
