import {renderToStaticMarkup} from 'react-dom/server';
import {beforeEach,expect,it,vi} from 'vitest';
import {adaptBusiness} from '../data/business-api';
import {BusinessInterview} from './BusinessWorkspace';
const h=vi.hoisted(()=>({state:{} as Record<string,unknown>,subjectId:undefined as string|undefined}));
vi.mock('./useAnalystInterview',()=>({useAnalystInterview:()=>h.state}));
vi.mock('../data/use-current-subject',()=>({useCurrentSubjectId:()=>h.subjectId}));
vi.mock('../data/hooks',()=>({useBusinessRecords:()=>({rows:[],reload:()=>undefined}),useRecords:()=>({rows:[]})}));
vi.mock('./BusinessAgentShared',()=>({useWorkspaceCommand:()=>({busy:false}),BlueprintProjection:()=>null,useLaneNames:()=>undefined,ExpandableDiagram:({children}:{children:unknown})=>children,ReadinessSummary:()=>null,useBusinessReadiness:()=>({})}));
const id=(n:number)=>'a8900000-0000-4000-8000-'+String(n).padStart(12,'0');
const blueprint={schema_version:'4',metadata:{name:'虚构业务',purpose:'自然对话'},workflow:null,fields:[],ui_fields:[],rules:[],statuses:[],transitions:[],requirements:[],bindings:[],configuration:{plugins:[],triggers:[],sla:[],notifications:[],metrics:[],views:[]},permission_policies:[],capabilities:[],runtime_definition:{human_tasks:[],status_mappings:[]}};
const draft=adaptBusiness({id:id(1),draft_id:id(2),owner_id:id(3),revision:1,blueprint,created_at:'2026-10-14T00:00:00Z',updated_at:'2026-10-14T00:00:00Z'});
beforeEach(()=>{h.subjectId=undefined;h.state={draft,messages:[],roles:[],models:[],modelId:'',api:false,busy:false,loading:false,sessionKey:'test',sendBlocked:false,inputBlocked:false,waiting:false,rolesLoading:false,rolesError:'',conversation:{status:'active'},readiness:{facts:[]}};});
it('does not insert a dead role action into an unconfirmed empty Draft conversation',()=>{
 const html=renderToStaticMarkup(<BusinessInterview/>);
 expect(html).not.toContain('指定已有角色');expect(html).toContain('业务流程需经提案确认后');expect(html).not.toContain('可使用 → 分隔');
 expect(html).not.toContain('先查看并确认变更提案，再逐节点');
});
it.each([['accepted','说明已保存，等待开始分析。'],['generating','业务分析助手正在分析…']])('presents truthful %s progress with editable composition and prevents a second send', (status,message)=>{
 Object.assign(h.state,{turn:{status},waiting:true,sendBlocked:true});
 const html=renderToStaticMarkup(<BusinessInterview/>);
 expect(html).toContain(message);expect(html).not.toMatch(/<textarea[^>]*disabled/);expect(html).toMatch(/<button[^>]*disabled[^>]*>发送 ↗/);
 if(status==='accepted')expect(html).not.toContain('业务分析助手正在分析');
});
it('renders retained speaker labels and natural paragraphs without inferring confirmation',()=>{
 Object.assign(h.state,{turn:{status:'questions'},messages:[{id:id(5),role:'user',text:'第一段\n\n第二段'},{id:id(6),role:'assistant',text:'还有哪些例外？\n请补充说明。'}]});
 const html=renderToStaticMarkup(<BusinessInterview/>);
 expect(html).toContain('<strong>你</strong>');expect(html).toContain('第一段\n\n第二段');expect(html).toContain('还有哪些例外？\n请补充说明。');
 expect(html).toContain('前面的对话继续分析');expect(html).not.toContain('变更已确认');
});
it('shows a failed analysis reason without the in-progress spinner',()=>{
 Object.assign(h.state,{turn:{status:'failed'},messages:[{id:id(8),role:'assistant',text:'proposal_not_executable'}]});
 const html=renderToStaticMarkup(<BusinessInterview/>);
 expect(html).not.toContain('业务分析助手正在分析');
 expect(html).toContain('本次分析未完成');
 expect(html).toContain('proposal_not_executable');
});
it('shows a read-only recovery action after polling fails',()=>{
 Object.assign(h.state,{readIssue:true,error:'读取失败',sendBlocked:true});
 const html=renderToStaticMarkup(<BusinessInterview/>);expect(html).toContain('读取分析状态');expect(html).not.toContain('继续本轮分析');
});

function draftWithRoleNeed(){
 const workflow={id:id(10),revision:1,bpmn_xml:'<definitions/>',nodes:[{id:id(11),name:'人工审核',kind:'human_task',role_requirement_id:id(12),capability_requirement_id:null,permission_policy:null,knowledge_needs:[],role_need:'审核员',capability_need:null}]};
 const requirements=[{id:id(12),kind:'business_role',description:'审核员',source_node_id:id(11),origin:'business_interview',mandatory:true,confirmed:true}];
 return adaptBusiness({id:id(1),draft_id:id(2),owner_id:id(3),revision:2,blueprint:{...blueprint,workflow,requirements},created_at:'2026-10-14T00:00:00Z',updated_at:'2026-10-14T00:00:00Z'});
}
it('offers role mapping only for an active conversation with an existing node and usable role',()=>{
 Object.assign(h.state,{draft:draftWithRoleNeed(),roles:[{id:id(20),name:'审核员',usable:true,coverage:[]} ]});
 expect(renderToStaticMarkup(<BusinessInterview/>)).toContain('指定已有角色');
 h.state.conversation={status:'archived'};
 const archived=renderToStaticMarkup(<BusinessInterview/>);
 expect(archived).not.toContain('指定已有角色');expect(archived).not.toContain('确认角色映射');
});
it('explains missing usable roles without offering a dead mapping action',()=>{
 Object.assign(h.state,{draft:draftWithRoleNeed(),roles:[]});
 const html=renderToStaticMarkup(<BusinessInterview/>);
 expect(html).not.toContain('指定已有角色');expect(html).toContain("暂无可绑定角色，请联系管理员补充。草稿已保留。");
});
it.each([['unknown','本次调用结果未知'],['blocked','本次调用未完成'],['result_pending','调用回执已取得，但业务结果仍待核实']])('presents %s execution evidence ahead of a stale turn state without a spinner', (execution_state,message)=>{
 Object.assign(h.state,{turn:{status:'failed'},waiting:true,sendBlocked:true,pollingPaused:true,executionStatus:{execution_state,diagnostic_code:'timeout'}});
 const html=renderToStaticMarkup(<BusinessInterview/>);expect(html).toContain(message);expect(html).toContain('读取分析状态');expect(html).not.toContain('class="spinner"');expect(html).not.toContain('本次分析未完成，输入和历史已保留');expect(html).not.toContain('继续本轮分析');
});
it('labels a UI observation deadline as unconfirmed rather than model failure',()=>{
 Object.assign(h.state,{turn:{status:'generating'},waiting:true,sendBlocked:true,pollingPaused:true});
 const html=renderToStaticMarkup(<BusinessInterview/>);expect(html).toContain('结果待核实');expect(html).toContain('读取分析状态');expect(html).not.toContain('正在分析');expect(html).not.toContain('本次分析未完成');expect(html).not.toContain('class="spinner"');
});
it('shows a dedicated manual read spinner while retaining the paused turn without a sending spinner',()=>{
 Object.assign(h.state,{turn:{status:'generating'},waiting:true,sendBlocked:true,pollingPaused:true,busy:true,reading:true});
 const html=renderToStaticMarkup(<BusinessInterview/>);expect(html).toContain('正在读取分析状态');expect(html).toContain('class="spinner"');expect(html).not.toContain('业务分析助手正在分析');expect(html).not.toContain('正在保存你的说明');
});
it.each([[1,'本轮仍在处理中，尚未取得最终结果。'],[2,'本次调用结果未知，不会自动重试。'],[3,'读取未完成：请求未完成（状态码：503），请读取当前状态并检查服务。']])('visibly acknowledges manual read %s with the actual result', (sequence,message)=>{
 Object.assign(h.state,{turn:{status:'generating'},waiting:true,sendBlocked:true,pollingPaused:true,readFeedback:{sequence,message}});
 const html=renderToStaticMarkup(<BusinessInterview/>);expect(html).toContain('第 '+sequence+' 次读取');expect(html).toContain(message);expect(html).toContain('role="status"');
});
it('does not keep a generating spinner while execution status reads are unavailable',()=>{
 Object.assign(h.state,{turn:{status:'generating'},waiting:true,sendBlocked:true,readIssue:true,error:'请求未完成（状态码：503）'});
 const html=renderToStaticMarkup(<BusinessInterview/>);expect(html).toContain('状态码：503');expect(html).toContain('读取分析状态');expect(html).not.toContain('正在分析');expect(html).not.toContain('class="spinner"');
});
it('preserves the unknown receipt while explaining the explicitly ended lifecycle',()=>{
 Object.assign(h.state,{turn:{status:'cancelled'},waiting:true,sendBlocked:true,pollingPaused:true,executionStatus:{execution_state:'unknown',diagnostic_code:'unknown'}});
 const html=renderToStaticMarkup(<BusinessInterview/>);expect(html).toContain('本轮已结束，调用结果仍未知');expect(html).toContain('手动开始新一轮');expect(html).toContain('读取分析状态');expect(html).not.toContain('本轮分析已取消');expect(html).not.toContain('class="spinner"');
});
it('allows composing unsent text while an unresolved write keeps submission disabled, and says nothing extra while a turn simply runs',()=>{
 Object.assign(h.state,{turn:{status:'generating'},waiting:true,sendBlocked:true,inputBlocked:false});
 expect(renderToStaticMarkup(<BusinessInterview/>)).not.toContain('结果待核实，暂不能发送');
 Object.assign(h.state,{turn:{status:'questions'},waiting:false,sendBlocked:true,inputBlocked:false,pollingPaused:true,executionStatus:{execution_state:'unknown',diagnostic_code:null}});
 const html=renderToStaticMarkup(<BusinessInterview/>);expect(html).not.toMatch(/<textarea[^>]*disabled/);expect(html).toMatch(/<button[^>]*disabled[^>]*>发送 ↗/);expect(html).toContain("结果待核实，暂不能发送。可先在本页整理补充说明。");
});
it('keeps an archived conversation composer disabled independently of submission',()=>{
 Object.assign(h.state,{conversation:{status:'archived'},sendBlocked:true,inputBlocked:true});const html=renderToStaticMarkup(<BusinessInterview/>);expect(html).toMatch(/<textarea[^>]*disabled/);expect(html).not.toContain('可先整理补充说明');
});
it('renders another owner\'s api conversation read-only while the owner keeps write controls',()=>{
 Object.assign(h.state,{api:true,conversation:{status:'active',owner_id:id(9)},canContinue:true,canStartNewRound:true,canEndTurn:true,sendBlocked:false,inputBlocked:false});
 h.subjectId=id(8);
 const readonly=renderToStaticMarkup(<BusinessInterview/>);
 expect(readonly).toContain('此对话由其他人员创建，你可以查看，只有创建人可以继续对话。');
 expect(readonly).toMatch(/<textarea[^>]*disabled/);
 expect(readonly).not.toContain('继续本轮分析');expect(readonly).not.toContain('保留记录，开始新一轮');expect(readonly).not.toContain('结束本轮，保留记录');
 h.subjectId=id(9);
 const owned=renderToStaticMarkup(<BusinessInterview/>);
 expect(owned).not.toContain('此对话由其他人员创建');
 expect(owned).not.toMatch(/<textarea[^>]*disabled/);
 expect(owned).toContain('继续本轮分析');expect(owned).toContain('保留记录，开始新一轮');expect(owned).toContain('结束本轮，保留记录');
});

it('offers explicit end only when the hook has verified a cancellable unknown receipt',()=>{
 Object.assign(h.state,{turn:{status:'generating'},canEndTurn:true,waiting:true,sendBlocked:true,pollingPaused:true,executionStatus:{execution_state:'unknown',diagnostic_code:'timeout'}});
 expect(renderToStaticMarkup(<BusinessInterview/>)).toContain('结束本轮，保留记录');
 h.state.canEndTurn=false;expect(renderToStaticMarkup(<BusinessInterview/>)).not.toContain('结束本轮，保留记录');
});
it('advertises highest reasoning only with the server profile and retains synthetic qualification',()=>{
 h.state.modelQualification={analyst_execution_profile:'business-analyst-max/1',analyst_reasoning:true};
 expect(renderToStaticMarkup(<BusinessInterview/>)).toContain('最高推理配置，不受智能体调用额度策略限制');
 h.state.modelQualification={analyst_execution_profile:'business-analyst-max/1',analyst_reasoning:false};
 const without=renderToStaticMarkup(<BusinessInterview/>);expect(without).toContain('该模型不支持推理，业务分析的产出质量可能下降');expect(without).not.toContain('最高推理配置');
 h.state.modelQualification={};expect(renderToStaticMarkup(<BusinessInterview/>)).not.toContain('最高推理配置');
});
it('distinguishes explicit historical unknown acknowledgement from cancelling a pending Turn',()=>{
 Object.assign(h.state,{turn:{status:'failed'},canStartNewRound:true,canEndTurn:false,sendBlocked:true,pollingPaused:true,executionStatus:{execution_state:'unknown',diagnostic_code:'timeout'}});
 const before=renderToStaticMarkup(<BusinessInterview/>);expect(before).toContain('保留记录，开始新一轮');expect(before).not.toContain('结束本轮，保留记录');
 Object.assign(h.state,{historicalRoundReleased:true,canStartNewRound:false,sendBlocked:false});
 const after=renderToStaticMarkup(<BusinessInterview/>);expect(after).toContain('旧轮记录和未知回执已保留');expect(after).toContain('手动提交新一轮');expect(after).not.toContain('本轮已结束');
});
