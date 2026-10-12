import { useRef, useState } from 'react';
import type { AnalystProposal } from '../data/analyst-contract';
import { Button, Field, Input, Textarea } from '../ui/components';

/** Editable requests remain Human messages; they never overwrite the retained proposal. */
export function AnalystProposalRevision({proposal,busy,onRevise,onClose,onEditingChange}:{proposal:AnalystProposal;busy:boolean;onRevise:(request:string)=>Promise<boolean>;onClose:()=>void;onEditingChange:(dirty:boolean)=>void}){
  const nodes=proposal.proposed.workflow?.nodes??[];
  const [names,setNames]=useState(()=>nodes.map(node=>node.name));
  const [instruction,setInstruction]=useState('');
  const [submitting,setSubmitting]=useState(false),lock=useRef(false);
  const changed=names.some((name,index)=>name.trim()!==nodes[index].name)||!!instruction.trim();
  const valid=names.length===nodes.length&&names.every(name=>!!name.trim()&&name.trim().length<=200)&&instruction.length<=2000;
  function change(next:string[],text:string){setNames(next);setInstruction(text);onEditingChange(next.some((name,index)=>name.trim()!==nodes[index].name)||!!text.trim());}
  async function revise(){
    if(lock.current||busy||!changed||!valid||proposal.status!=='pending')return;
    lock.current=true;setSubmitting(true);
    const adjustments=names.flatMap((name,index)=>name.trim()===nodes[index].name?[]:[`第 ${index+1} 个节点“${nodes[index].name}”改为“${name.trim()}”`]);
    const request=['请根据以下修改重新生成业务方案：',...adjustments,instruction.trim()].filter(Boolean).join('\n');
    try{if(await onRevise(request))onClose();}finally{lock.current=false;setSubmitting(false);}
  }
  return <details className="spaced"><summary>修改流程与业务要求</summary>
    <p className="muted">修改节点名称或补充流程、条件和表单要求，再生成一份方案。新方案仍须核对并明确接受后保存。</p>
    <div className="form-layout">{nodes.map((node,index)=><Field label={'节点 '+(index+1)} key={node.id}><Input value={names[index]} disabled={busy||submitting} maxLength={200} onChange={event=>change(names.map((name,i)=>i===index?event.target.value:name),instruction)}/></Field>)}
      <Field label="流程和业务调整"><Textarea value={instruction} disabled={busy||submitting} maxLength={2000} onChange={event=>change(names,event.target.value)}/></Field>
      <Button variant="secondary" disabled={busy||!changed||!valid||proposal.status!=='pending'} busy={submitting} onClick={()=>void revise()}>重新生成方案</Button>
      <Button variant="secondary" disabled={busy||submitting||!changed} onClick={()=>change(nodes.map(node=>node.name),'')}>取消修改</Button>
    </div>
  </details>;
}
