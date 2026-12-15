import type { AnalystQuestionItem, AnalystTurn } from './analyst-contract';

export interface AnalystQuestionSource {turnId:string;revision:number;items:AnalystQuestionItem[]}
export type AnalystQuestionAnswer={kind:'option';id:string}|{kind:'custom';text:string};
export type AnalystQuestionAnswers=Readonly<Record<string,AnalystQuestionAnswer|undefined>>;
export type AnalystAnswerMessage={ok:true;text:string}|{ok:false;error:string};

/** A projection of already decoded evidence, never a request for more model suggestions. */
/** The light routing call answered the message itself: a reply, not a question for the person. */
export const isAnalystReply=(turn:AnalystTurn|undefined):boolean=>turn?.execution_kind==='provider_execution'&&turn.status==='questions'&&turn.provider_result?.reply===true;
export function analystQuestionSource(turn:AnalystTurn|undefined):AnalystQuestionSource|undefined{
 if(turn?.status!=='questions'||!turn.questions?.length||isAnalystReply(turn))return;
 const response=turn.execution_kind==='provider_execution'?turn.provider_result?.response:undefined;
 const items=response?.kind==='questions'&&response.question_set?response.question_set.items:
  turn.questions.map((question,index)=>({id:String(index+1),question,options:[]}));
 return {turnId:turn.id,revision:turn.revision,items};
}
export function analystAnswerText(item:AnalystQuestionItem,answer:AnalystQuestionAnswer|undefined):string|undefined{
 if(!answer)return;
 if(answer.kind==='option')return item.options.find(option=>option.id===answer.id)?.label;
 return /[^\p{White_Space}]/u.test(answer.text)?answer.text:undefined;
}
export function analystAnswerMessage(source:AnalystQuestionSource,answers:AnalystQuestionAnswers):AnalystAnswerMessage{
 const lines:string[]=[];
 for(const [index,item] of source.items.entries()){
  const answer=analystAnswerText(item,answers[item.id]);
  if(answer===undefined)return {ok:false,error:`请先完成第 ${index+1} 题。`};
  lines.push(`${index+1}. ${answer}`);
 }
 const text=`回答问题（来源 ${source.turnId}，修订 ${source.revision}）\n${lines.join('\n')}`;
 if([...text].length>8000)return {ok:false,error:'回答合计超过 8000 字，请精简后再提交。'};
 return {ok:true,text};
}
