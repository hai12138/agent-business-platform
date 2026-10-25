import {useState} from 'react';
import {proposalDefinition,realBlueprint} from '../data/business-api';
import {policyReferenceVersion,type PolicyDetail} from '../data/business-policy-contract';
import type {RecordModel} from '../data/contracts';
import type {CapabilityDeclaration,CapabilityDeclarationV4} from '../data/business-modeling-contract';
import {Alert,Button,Field,Radio,Select} from '../ui/components';
import type {BusinessPolicyController,PolicyState} from './business-policy-controller';
export function BusinessPolicySelection({record,controller,state,blocked,onSaved}:{record:RecordModel;controller:BusinessPolicyController;state:PolicyState;blocked:boolean;onSaved:()=>void}){
 const blueprint=realBlueprint(record),[target,setTarget]=useState(''),[choice,setChoice]=useState(''),[selected,setSelected]=useState<PolicyDetail>(),[proposal,setProposal]=useState<RecordModel>(),[message,setMessage]=useState(''),[selectedRevision,setSelectedRevision]=useState(0),[stored,setStored]=useState<RecordModel[]>([]);
 const capabilities=blueprint.capabilities,needs=blueprint.requirements.filter(n=>n.kind==='business_permission_policy'&&n.confirmed),cap=capabilities.find(c=>'cap:'+c.id===target),need=needs.find(n=>'need:'+n.id===target);
 const choose=async(id:string)=>{setChoice('');setSelected(undefined);setMessage('');await controller.read(async()=>{const candidate=state.candidates.find(c=>c.id===id);if(!candidate)throw new Error('请重新读取可用目录');const version=Number(policyReferenceVersion(candidate.fields.version)),detail=await controller.repository.detail(id,version);if(!detail.head.enabled||detail.head.current_version!==version||cap&&detail.selected.definition.action!==cap.kind.toLowerCase())throw new Error('策略版本已变化或类型不匹配，请重新选择');setChoice(id);setSelected(detail);setSelectedRevision(record.revision);return {};});};
 const submit=async()=>{if(!selected||!choice||selectedRevision!==record.revision)return;setMessage('');if(need){const result=await controller.modeling('bind',()=>controller.model.bind(record,need.id,choice,String(selected.selected.version)));if(result){setMessage('需求绑定已保存；没有生成能力执行引用。');onSaved();}return;}
  if(!cap||!['4','5'].includes(blueprint.schema_version))return;
  const value=capabilities.map(c=>{if(c.id!==cap.id)return c;const {authorization_requirement:discarded,...rest}=c;void discarded;return {...rest,authorization:{resource_id:choice,version:String(selected.selected.version)}};}) as (CapabilityDeclaration|CapabilityDeclarationV4)[];
  const result=await controller.modeling('propose',()=>controller.model.propose(record,{statement:'明确选择业务能力策略精确版本',operations:[{kind:'set_capabilities',value}]}));if(result)setProposal(result);
 };
 const complete=async(confirm:boolean)=>{if(!proposal)return;const result=await controller.modeling('confirm',()=>confirm?controller.model.confirm(record,proposal):controller.model.reject(record,proposal),proposal);if(result){setProposal(undefined);setChoice('');setSelected(undefined);setMessage(confirm?'已确认提案，业务引用已更新。':'提案已拒绝，原业务引用不变；拒绝审计保留。');onSaved();}};
 return <section className="business-policy-selection"><p>需求绑定用于记录准备情况；能力执行引用必须另行生成并确认提案。不会默认选择、自动升级或替换旧引用。</p>
 {!['4','5'].includes(blueprint.schema_version)&&<Alert tone="amber">当前蓝图不支持此能力选版入口；不会自动升级蓝图。</Alert>}
 {!proposal&&<><Button variant="secondary" disabled={blocked} onClick={()=>void controller.read(async()=>{setStored((await controller.model.proposals(record.id)).filter(p=>p.status==='Needs Confirmation'&&proposalDefinition(p).interview.operations.some(o=>o.kind==='set_capabilities')));return {};})}>读取已有选版提案</Button>{stored.map(p=><p key={p.id}>提案 {p.id} · 基础修订 {p.revision} <Button variant="secondary" disabled={blocked} onClick={()=>setProposal(p)}>审阅已存提案</Button></p>)}</>}
 {selected&&selectedRevision!==record.revision&&<Alert tone="amber">业务修订已变化，原选择保留供核对；请读取目录并重新选择后再提交。</Alert>}
 {!proposal?<><Field label="配置对象"><Select disabled={blocked} value={target} onChange={e=>{setTarget(e.target.value);setChoice('');setSelected(undefined);}}><option value="">请选择需求或已有业务能力</option>{needs.map(n=><option key={n.id} value={'need:'+n.id}>需求绑定 · {n.description}</option>)}{['4','5'].includes(blueprint.schema_version)&&capabilities.map(c=><option key={c.id} value={'cap:'+c.id}>能力执行引用 · {c.name}（{c.kind}）</option>)}</Select></Field>
 {cap&&<p>当前执行约束：{'authorization' in cap&&cap.authorization?cap.authorization.resource_id+' · 版本 '+cap.authorization.version:'原内联要求（确认后将被明确替换）'}</p>}
 {need&&<p>当前需求绑定：{blueprint.bindings.find(b=>b.requirement_id===need.id)?.reference.resource_id??'未绑定'}；不改变能力执行引用。</p>}
 <Button variant="secondary" disabled={blocked} onClick={()=>{setChoice('');setSelected(undefined);void controller.loadCandidates();}}>读取当前可用策略</Button>
 <fieldset disabled={blocked||!target}><legend>选择精确版本（不默认选择）</legend>{state.candidates.map(item=><div key={item.id}><Radio name="business-policy-choice" label={item.name+' · 版本 '+String(item.fields.version)} checked={choice===item.id} onChange={()=>void choose(item.id)}/><small>{item.id}</small></div>)}{!state.candidates.length&&<p>暂无当前可用且可读的策略。</p>}</fieldset>
 {selected&&<p>已选：{selected.head.id} · 定义版本 {selected.selected.version} · {selected.selected.definition.action}</p>}
 <Button disabled={blocked||!selected||selectedRevision!==record.revision||!target||!(need?state.rights?.bind:state.rights?.propose)} onClick={()=>void submit()}>{need?'确认需求绑定':'生成选版提案'}</Button>
 </>:<><h3>明确确认以下变更</h3><p>旧版重选和内联替换都需要本次确认；已保存提案关闭后仍保留。</p>{proposalDefinition(proposal).diff.map((d,i)=><div key={i}><h4>{d.section}</h4><p>变更前：{d.before}</p><p>变更后：{d.after}</p></div>)}<p>提案 ID：{proposal.id} · 基础修订 {proposal.revision}</p><Button variant="secondary" disabled={blocked||!state.rights?.confirm} onClick={()=>void complete(false)}>拒绝此提案</Button><Button disabled={blocked||!state.rights?.confirm||record.revision!==proposal.revision} onClick={()=>void complete(true)}>确认执行引用变更</Button></>}
 {message&&<Alert>{message}</Alert>}
 </section>;
}
