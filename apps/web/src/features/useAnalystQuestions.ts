import {useRef,useState} from 'react';
import type {AnalystTurn} from '../data/analyst-contract';
import {analystAnswerMessage,analystAnswerText,analystQuestionSource,type AnalystQuestionAnswer,type AnalystQuestionAnswers,type AnalystQuestionSource} from '../data/analyst-question-answers';

export interface AnalystQuestionDraft {source:AnalystQuestionSource;answers:AnalystQuestionAnswers;page:number;retired:boolean}
interface Memory {scope:string;draft?:AnalystQuestionDraft;retiredIds:readonly string[]}
const sameSource=(a:AnalystQuestionSource,b:AnalystQuestionSource)=>a.turnId===b.turnId&&a.revision===b.revision;
function observe(memory:Memory,scope:string,turn:AnalystTurn|undefined):Memory{
 if(memory.scope!==scope)memory={scope,retiredIds:[]};
 const source=analystQuestionSource(turn),old=memory.draft;
 if(source&&old&&sameSource(source,old.source))return memory;
 // A known old history item can never replace or reopen a retired question set.
 if(source&&memory.retiredIds.includes(source.turnId))return memory;
 if(!turn)return memory; // Loading/temporary auth loss does not mean a message was accepted.
 const retiredIds=old&&!memory.retiredIds.includes(old.source.turnId)?[...memory.retiredIds,old.source.turnId]:memory.retiredIds;
 if(source)return {scope,retiredIds,draft:{source,answers:{},page:0,retired:false}};
 if(old&&!old.retired)return {...memory,retiredIds,draft:{...old,retired:true}};
 return memory;
}

/** Call in the parent, including while the question child is hidden or loading. */
export function useAnalystQuestions(scope:string,turn:AnalystTurn|undefined){
 const owner=useRef({scope});if(owner.current.scope!==scope)owner.current={scope};
 const token=owner.current;
 const [saved,setSaved]=useState<Memory>(()=>({scope,retiredIds:[]}));
 const memory=observe(saved,scope,turn);if(memory!==saved)setSaved(memory);
 const live=useRef({token,memory});live.current={token,memory};
 const draft=memory.draft;
 const owns=()=>live.current.token===token&&live.current.memory.draft?.source===draft?.source;
 const current=()=>owns()&&!!draft&&!live.current.memory.draft?.retired;
 function update(change:(value:AnalystQuestionDraft)=>AnalystQuestionDraft,review=false){
  if(!owns()||!draft||!review&&!current())return;
  setSaved(previous=>previous.scope===scope&&previous.draft?.source===draft.source?{...previous,draft:change(previous.draft)}:previous);
 }
 function answer(id:string,value:AnalystQuestionAnswer){
  if(!draft?.source.items.some(item=>item.id===id))return;
  update(valueBefore=>({...valueBefore,answers:{...valueBefore.answers,[id]:value}}));
 }
 function show(page:number){
  if(!draft||!Number.isInteger(page)||page<0||page>draft.source.items.length)return;
  update(value=>({...value,page}),true);
 }
 return {draft,current,answer,show,
  answered:draft?.source.items.filter(item=>analystAnswerText(item,draft.answers[item.id])!==undefined).length??0,
  message:draft?analystAnswerMessage(draft.source,draft.answers):undefined,
 };
}
