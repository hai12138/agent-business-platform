import { Children,isValidElement,type ReactElement,type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { expect,it,vi } from 'vitest';
import type { AnalystProposal } from '../data/analyst-contract';
import { adaptBusiness,decodeBlueprint } from '../data/business-api';
import { reviewProposalDefinition } from '../data/business-modeling-view';
import { AnalystProposalReview } from './AnalystProposalReview';
import { ProposalAcceptButton,StructuredProposalDiff } from './BusinessModelingEvidence';

const id='a1100000-0000-4000-8000-000000000001';
const manifest={resource_id:'a1100000-0000-4000-8000-000000000002',version:'2'};
const service={resource_id:'a1100000-0000-4000-8000-000000000003',version:'service-r4'};
const calendar={resource_id:'a1100000-0000-4000-8000-000000000004',version:'calendar-r3'};
const channel={resource_id:'a1100000-0000-4000-8000-000000000005',version:'channel-r8'};
const legacy=decodeBlueprint({schema_version:'4',metadata:{name:'Human review',purpose:'Review exact proposed values'},workflow:{id,revision:1,bpmn_xml:'<definitions/>',nodes:[{id:'review-task',name:'Human review task',kind:'human_task',role_requirement_id:null,capability_requirement_id:null,permission_policy:null,knowledge_needs:[],role_need:null,capability_need:null}]},fields:[],ui_fields:[],rules:[],statuses:[],transitions:[],requirements:[],bindings:[],configuration:{plugins:[],triggers:[],sla:[],notifications:[],metrics:[],views:[]},capabilities:[],permission_policies:[],runtime_definition:{human_tasks:[],status_mappings:[]}});
const proposed=decodeBlueprint({...legacy,schema_version:'5',plugin_runtime:{bindings:[{id,manifest,mechanism:'notification',service_identity:service,node_id:'review-task',calendar,channel,parameters:[{name:'enabled',value:true},{name:'delay',value:60},{name:'message',value:'  exact message\n🙂  '},{name:'destination',value:channel,resource_kind:'channel'}]}]}});
const draft=adaptBusiness({id,draft_id:id,owner_id:id,revision:1,blueprint:legacy,created_at:'2026-10-08T00:00:00Z',updated_at:'2026-10-08T00:00:00Z'});
const proposal:AnalystProposal={id,business_id:id,base_revision:1,interview:{statement:'Review exact plugin declaration',operations:[{kind:'set_plugin_runtime',value:proposed.schema_version==='5'?proposed.plugin_runtime:{bindings:[]}}]},proposed,diff:[{section:'schema_version',before:'4',after:'5'},{section:'plugin_runtime',before:'null',after:'new'}],actor_id:id,created_at:'2026-10-08T00:00:00Z',trace_id:id,status:'pending',provider:'deterministic'};

function props(value=proposal) {
 return {draft,proposal:value,open:true,busy:false,error:'',onClose:vi.fn(),onDecide:vi.fn().mockResolvedValue(true)};
}
function acceptButton(element:ReactElement<{footer:ReactElement<{children:ReactNode}>}>) {
 const accept=Children.toArray(element.props.footer.props.children).find(child=>isValidElement(child)&&child.type===ProposalAcceptButton);
 if(!isValidElement<Parameters<typeof ProposalAcceptButton>[0]>(accept))throw new Error('Actual review acceptance button missing');
 return ProposalAcceptButton(accept.props);
}

it('renders the actual Analyst review with exact v4/v5 identities, versions and typed parameters before accepting',async()=>{
 const input=props(),original=JSON.stringify(input.proposal),view=AnalystProposalReview(input),html=renderToStaticMarkup(view);
 for(const text of ['v4','v5',id,manifest.resource_id,service.resource_id,'service-r4',calendar.resource_id,'calendar-r3',channel.resource_id,'channel-r8','机制：通知','enabled / 布尔值 = true','delay / 数字 = 60','destination / 渠道','exact message','\\n🙂','参数','原流程节点','review-task'])expect(html).toContain(text);
 expect(html).not.toContain('请核实结构化定义');
 expect(html).toContain('&quot;  exact message\\n🙂  &quot;');
 const button=acceptButton(view);
 expect(button.props.disabled).toBe(false);
 button.props.onClick();
 await Promise.resolve();
 expect(input.onDecide).toHaveBeenCalledExactlyOnceWith(true);
 expect(input.onClose).toHaveBeenCalledOnce();
 expect(JSON.stringify(input.proposal)).toBe(original);
});

it.each(['unknown section','hidden changed field','malformed mechanism','malformed stored draft','empty diff'])('prevents actual Analyst confirmation for %s even if its handler is invoked',name=>{
 const input=props();
 if(name==='unknown section')input.proposal={...proposal,diff:[...proposal.diff,{section:'future_policy',before:'old',after:'new'}]};
 if(name==='hidden changed field')input.proposal={...proposal,proposed:{...proposed,future_policy:{grant:true}} as unknown as typeof proposed,diff:[]};
 if(name==='malformed mechanism')input.proposal={...proposal,proposed:{...proposed,plugin_runtime:{bindings:[{id,manifest,mechanism:['notification'],service_identity:service,parameters:[]}]}} as unknown as typeof proposed};
 if(name==='malformed stored draft')input.draft={...draft,fields:{...draft.fields,s2_blueprint:'{invalid'}};
 if(name==='empty diff')input.proposal={...proposal,proposed:legacy,diff:[]};
 const view=AnalystProposalReview(input),html=renderToStaticMarkup(view),button=acceptButton(view);
 expect(html).toContain('当前不能接受变更');
 expect(button.props.disabled).toBe(true);
 button.props.onClick();
 expect(input.onDecide).not.toHaveBeenCalled();
 expect(input.onClose).not.toHaveBeenCalled();
});

it('includes changed plugin declarations even when the supplied diff omits them',()=>{
 const input=props({...proposal,diff:[{section:'metadata',before:'old',after:'new'}]}),view=AnalystProposalReview(input);
 expect(renderToStaticMarkup(view)).toContain(manifest.resource_id);
 expect(acceptButton(view).props.disabled).toBe(false);
});

it('shows both original and replacement v5 references, parameters and a removed optional reference',()=>{
 if(proposed.schema_version!=='5')throw new Error('Expected v5 fixture');
 const binding=proposed.plugin_runtime.bindings[0],after=decodeBlueprint({...proposed,plugin_runtime:{bindings:[{...binding,manifest:{...manifest,version:'3'},service_identity:{...service,version:'service-r5'},channel:null,parameters:[{name:'message',value:'replacement message'}]}]}});
 const input={...props({...proposal,proposed:after,diff:[{section:'plugin_runtime',before:'original',after:'replacement'}]}),draft:{...draft,fields:{...draft.fields,s2_blueprint:JSON.stringify(proposed)}}};
 const view=AnalystProposalReview(input),html=renderToStaticMarkup(view);
 for(const text of ['@ &quot;2&quot;','@ &quot;3&quot;','service-r4','service-r5','channel-r8','渠道：未声明','exact message','replacement message'])expect(html).toContain(text);
 expect(acceptButton(view).props.disabled).toBe(false);
});

it.each([{busy:true},{proposal:{...proposal,status:'confirmed' as const}},{proposal:{...proposal,status:'rejected' as const}}])('retains busy and terminal confirmation guards',patch=>{
 const input={...props(),...patch},button=acceptButton(AnalystProposalReview(input));
 expect(button.props.disabled).toBe(true);
 button.props.onClick();
 expect(input.onDecide).not.toHaveBeenCalled();
});
it('keeps the review dismissible and offers a read-only recovery without repeating an uncertain confirmation',async()=>{
 const input={...props(),readRequired:true,onRead:vi.fn().mockResolvedValue(undefined)},view=AnalystProposalReview(input);
 const html=renderToStaticMarkup(view);expect(html).toContain('读取提案和草稿');expect(view.props.dismissible).toBe(true);
 const accept=acceptButton(view);expect(accept.props.disabled).toBe(true);accept.props.onClick();expect(input.onDecide).not.toHaveBeenCalled();
 const read=Children.toArray(view.props.footer.props.children).find(child=>isValidElement<{children:ReactNode}>(child)&&child.props.children==='读取提案和草稿');
 if(!isValidElement<{onClick:()=>void}>(read))throw new Error('Read recovery button missing');
 read.props.onClick();await Promise.resolve();expect(input.onRead).toHaveBeenCalledOnce();expect(input.onDecide).not.toHaveBeenCalled();
});

it('preserves the existing v4 metadata confirmation',()=>{
 const next={...legacy,metadata:{...legacy.metadata,purpose:'Human updated purpose'}},input=props({...proposal,proposed:next,diff:[{section:'metadata',before:'old',after:'new'}]});
 const view=AnalystProposalReview(input);
 expect(renderToStaticMarkup(view)).toContain('Human updated purpose');
 expect(acceptButton(view).props.disabled).toBe(false);
});

it('uses the same complete review and guarded acceptance on the real Business proposal surface',()=>{
 const record={id,module:'proposals' as const,source:'api' as const,name:'Review',description:proposal.interview.statement,status:'Needs Confirmation',revision:1,updatedAt:proposal.created_at,links:[id],fields:{target:id,base_revision:1,s2_proposal:JSON.stringify(proposal)}};
 const review=reviewProposalDefinition(draft,record),onAccept=vi.fn();
 expect(renderToStaticMarkup(<StructuredProposalDiff record={draft} proposal={record} review={review}/>)).toContain(manifest.resource_id);
 const accepted=ProposalAcceptButton({reviewable:review.reviewable,onAccept,children:'接受变更'});
 accepted.props.onClick();expect(onAccept).toHaveBeenCalledOnce();
 const unknown={...record,fields:{...record.fields,s2_proposal:JSON.stringify({...proposal,diff:[{section:'unknown',before:'old',after:'new'}]})}},blocked=reviewProposalDefinition(draft,unknown);
 expect(renderToStaticMarkup(<StructuredProposalDiff record={draft} proposal={unknown} review={blocked}/>)).toContain('当前不能接受变更');
 const denied=ProposalAcceptButton({reviewable:blocked.reviewable,onAccept,children:'接受变更'});
 expect(denied.props.disabled).toBe(true);denied.props.onClick();expect(onAccept).toHaveBeenCalledOnce();
});

it('keeps a non-owner review visible while disabling every decision control',()=>{
 const input={...props(),readOnly:true},view=AnalystProposalReview(input);renderToStaticMarkup(view);
 const accept=acceptButton(view);
 expect(accept.props.disabled).toBe(true);accept.props.onClick();expect(input.onDecide).not.toHaveBeenCalled();
 const reject=Children.toArray(view.props.footer.props.children).find(child=>isValidElement<{children:ReactNode;disabled?:boolean}>(child)&&child.props.children==='拒绝');
 expect(isValidElement<{children:ReactNode;disabled?:boolean}>(reject)&&reject.props.disabled).toBe(true);
 const owner=AnalystProposalReview({...props(),onRevise:vi.fn().mockResolvedValue(true)});
 expect(renderToStaticMarkup(owner)).toContain('修改流程与业务要求');
 expect(renderToStaticMarkup(AnalystProposalReview({...props(),onRevise:vi.fn().mockResolvedValue(true),readOnly:true}))).not.toContain('修改流程与业务要求');
});
