import {useEffect,useRef} from 'react';
import {analystAnswerMessage,analystAnswerText,type AnalystQuestionAnswer} from '../data/analyst-question-answers';
import {Button,Textarea} from '../ui/components';
import type {AnalystQuestionDraft} from './useAnalystQuestions';
import './analyst-question-card.css';

interface Props {
 draft:AnalystQuestionDraft;readOnly:boolean;submitBlocked:boolean;busy:boolean;
 catalogRoles?:readonly string[];
 onAnswer:(id:string,answer:AnalystQuestionAnswer)=>void;onShow:(page:number)=>void;onSubmit:()=>void;
}
export function AnalystQuestionCard({draft,readOnly,submitBlocked,busy,catalogRoles=[],onAnswer,onShow,onSubmit}:Props){
 const {source,answers,page,retired}=draft,{items}=source;
 const item=items[page],answer=item?answers[item.id]:undefined,locked=retired||readOnly;
 const answered=items.filter(row=>analystAnswerText(row,answers[row.id])!==undefined).length;
 const roleChoices=item&&item.question.includes('已有角色')?catalogRoles.filter(name=>!item.options.some(option=>option.label===name)):[];
 const message=analystAnswerMessage(source,answers);
 const heading=useRef<HTMLHeadingElement>(null),previous=useRef('');
 const location=source.turnId+':'+source.revision+':'+page;
 useEffect(()=>{
  if(previous.current&&previous.current!==location)heading.current?.focus();
  previous.current=location;
 },[location]);
 return <section className="analyst-question-card" aria-label="业务分析问题">
  <p className="muted" aria-live="polite">{item?`第 ${page+1} / ${items.length} 题`:'回答汇总'} · 已答 {answered} / {items.length}</p>
  <h3 ref={heading} tabIndex={-1}>{item?item.question:'检查回答后，一次提交'}</h3>
  {retired&&<p role="status">这组问题已结束回答，以下内容仅供查看，不会重复发送。</p>}
  {item?<>
   {!!item.options.length&&<fieldset disabled={locked}>
    <legend className="sr-only">选择推荐答案或自行填写</legend>
    {item.options.map(option=><label className="analyst-question-option" key={option.id}>
     <input type="radio" name={'question-'+source.turnId+'-'+item.id} checked={answer?.kind==='option'&&answer.id===option.id} onChange={()=>onAnswer(item.id,{kind:'option',id:option.id})}/>
     <span>{option.label}{option.description&&<small>{option.description}</small>}</span>
    </label>)}
    {roleChoices.map(name=><label className="analyst-question-option" key={name}>
     <input type="radio" name={'question-'+source.turnId+'-'+item.id} checked={answer?.kind==='custom'&&answer.text===name} onChange={()=>onAnswer(item.id,{kind:'custom',text:name})}/>
     <span>{name}</span>
    </label>)}
    <label className="analyst-question-option"><input type="radio" name={'question-'+source.turnId+'-'+item.id} checked={answer?.kind==='custom'&&!roleChoices.includes(answer.text)} onChange={()=>onAnswer(item.id,{kind:'custom',text:''})}/><span>其他（自行填写）</span></label>
   </fieldset>}
   {(!item.options.length||answer?.kind==='custom')&&<Textarea aria-label={'第 '+(page+1)+' 题的回答'} placeholder="填写你的回答，回车可换行" value={answer?.kind==='custom'?answer.text:''} readOnly={locked} onChange={event=>onAnswer(item.id,{kind:'custom',text:event.target.value})}/>}
   <div className="analyst-question-actions"><Button type="button" variant="secondary" disabled={page===0} onClick={()=>onShow(page-1)}>上一题</Button><Button type="button" variant="secondary" onClick={()=>onShow(page+1)}>{page===items.length-1?'查看汇总':'下一题'}</Button></div>
  </>:<>
   <ol className="analyst-question-summary">{items.map((row,index)=><li key={row.id}>
    <strong>{row.question}</strong><p>{analystAnswerText(row,answers[row.id])??'尚未回答'}</p>
    <Button type="button" variant="ghost" onClick={()=>onShow(index)}>{retired?'查看':'修改'}第 {index+1} 题</Button>
   </li>)}</ol>
   {!retired&&!message.ok&&<p role="status">{message.error}</p>}
   {!retired&&<Button type="button" busy={busy} disabled={locked||submitBlocked||!message.ok} onClick={()=>{if(!locked&&!submitBlocked&&message.ok)onSubmit();}}>提交全部回答</Button>}
  </>}
  {!retired&&submitBlocked&&<p className="muted">当前暂不能提交，请先核实会话与分析状态。回答保留在当前页面。</p>}
 </section>;
}
