/** Production editor/controller/client on a closed synthetic HTTP transport; no real API calls. */
import {useState} from 'react';
import {createRoot} from 'react-dom/client';
import {accessToken} from '../src/data/access';
import {adaptBusiness,decodeBlueprint,realBlueprint} from '../src/data/business-api';
import {fixture as seed,id} from '../src/data/runtime-role-authoring.fixture';
import type {Interview,Proposal} from '../src/data/business-modeling-contract';
import type {RecordModel} from '../src/data/contracts';
import {RuntimeRoleEditor} from '../src/features/RuntimeRoleEditor';
import {Alert,Button,Field,Select} from '../src/ui/components';
import '../src/styles.css';import '../src/ui/foundation.css';import '../src/ui/motion.css';import '../src/ui/workspaces.css';import '../src/ui/responsive.css';import '../src/features/business-agent.css';
const storageKey='abp.fixture.runtime-role.v1',time='2026-11-02T00:00:00Z';
type Mode='success'|'proposal-lost'|'confirm-lost'|'403'|'409';
interface Fixture {sample:number;actor:string;mode:Mode;read:'match'|'empty'|'404';rolesAvailable:boolean;denied:boolean;business:RecordModel;history:RecordModel[];proposals:Proposal[];proposalPosts:number;confirmPosts:number;gets:number}
function fresh(sample=0):Fixture{const f=seed(),business={...f.record,id:id(100+sample)};return {sample,actor:id(3),mode:'success',read:'match',rolesAvailable:true,denied:false,business,history:f.history.map(row=>({...row,fields:{...row.fields,target:business.id}})),proposals:[],proposalPosts:0,confirmPosts:0,gets:0};}
let state:Fixture=sessionStorage.getItem(storageKey)?JSON.parse(sessionStorage.getItem(storageKey)!):fresh();let notify=()=>{};
function save(){sessionStorage.setItem(storageKey,JSON.stringify(state));notify();}
const dto=(record:RecordModel)=>({id:record.id,draft_id:id(9),owner_id:id(3),revision:record.revision,blueprint:realBlueprint(record),created_at:time,updated_at:time});
const json=(value:unknown,status=200)=>new Response(JSON.stringify(value),{status,headers:{'Content-Type':'application/json'}});
window.fetch=async(input,init)=>{
 const url=new URL(typeof input==='string'?input:input instanceof URL?input.href:input.url,location.origin),path=url.pathname,method=init?.method??'GET',body=init?.body?JSON.parse(String(init.body)):undefined;
 if(url.origin!==location.origin||!path.startsWith('/api/v1/'))throw Error('Synthetic transport refuses external requests');
 if(method==='GET'){state.gets++;save();}
 if(path==='/api/v1/access/decisions'&&method==='POST')return json({...body,resource_id:body.resource_id??null,subject_id:state.actor,subject_type:'human',policy_version:1,decision:state.denied?'deny':'allow',decision_code:'synthetic',reason:'synthetic only',trace_id:id(99),timestamp:time});
 const base='/api/v1/businesses/'+state.business.id;
 if(path===base&&method==='GET')return json(dto(state.business));
 if(path===base+'/revisions'&&method==='GET')return json(state.history.map(row=>({business_id:state.business.id,number:row.revision,blueprint:JSON.parse(String(row.fields.s2_blueprint)),created_at:time})));
 if(path===base+'/resources/business_role'&&method==='GET')return json({state:'candidate',resource:null,candidates:(state.rolesAvailable?seed().roles:seed().roles.slice(0,1)).map(role=>({id:role.id,kind:'business_role',name:role.name,version:String(role.fields.version),usable:true,published:false,coverage:[],validity_verified:true,access_verified:true,evidence_origin:'authoritative'}))});
 if(path===base+'/proposals'&&method==='GET')return state.read==='404'?json({code:'not_found'},404):json(state.read==='empty'?[]:state.proposals);
 if(path===base+'/proposals'&&method==='POST'){
  state.proposalPosts++;save();if(state.mode==='403'||state.mode==='409')return json({code:'synthetic_rejection'},Number(state.mode));if(body.expected_revision!==state.business.revision)return json({code:'conflict'},409);
  const interview=body.interview as Interview,[runtime,workflow]=interview.operations;if(runtime.kind!=='set_runtime_definition'||workflow.kind!=='set_workflow')return json({code:'invalid'},422);
  const before=realBlueprint(state.business),proposed=decodeBlueprint({...before,runtime_definition:runtime.value,workflow:workflow.value});
  const proposal:Proposal={id:id(1000+state.sample*100+state.proposalPosts),business_id:state.business.id,base_revision:state.business.revision,interview,proposed,diff:['runtime_definition','workflow'].map(section=>({section,before:JSON.stringify(Reflect.get(before,section)),after:JSON.stringify(Reflect.get(proposed,section))})),actor_id:state.actor,created_at:time,trace_id:id(99),status:'pending',provider:'deterministic'};
  state.proposals.push(proposal);save();if(state.mode==='proposal-lost')throw TypeError('Synthetic accepted proposal response lost');return json(proposal,201);
 }
 const match=path.match(/\/proposals\/([^/]+)\/(confirm|reject)$/);
 if(match&&method==='POST'){
  const proposal=state.proposals.find(row=>row.id===match[1]);if(!proposal)return json({code:'not_found'},404);
  if(match[2]==='reject'){proposal.status='rejected';save();return json(proposal);}
  state.confirmPosts++;save();if(body.expected_revision!==state.business.revision)return json({code:'conflict'},409);
  proposal.status='confirmed';state.business=adaptBusiness({...dto(state.business),revision:state.business.revision+1,blueprint:proposal.proposed});state.history.push({...state.history[0],revision:state.business.revision,fields:{target:state.business.id,s2_blueprint:JSON.stringify(proposal.proposed)}});save();if(state.mode==='confirm-lost')throw TypeError('Synthetic accepted confirmation response lost');return json(dto(state.business));
 }
 throw Error('Unexpected synthetic route: '+method+' '+path);
};
accessToken.accept('synthetic-runtime-role-only',3600);
function FixtureApp(){const [,rerender]=useState(0),[open,setOpen]=useState(false);notify=()=>rerender(value=>value+1);return <main style={{padding:'clamp(12px,3vw,28px)',maxWidth:1100,margin:'auto'}}><h1>运行角色提案 · 合成验证</h1><Alert tone="amber">此页只使用合成业务、角色与响应；真实 API、模型和人员授权调用均为 0。</Alert><Field label="写入情景"><Select value={state.mode} onChange={event=>{state.mode=event.target.value as Mode;save();}}><option value="success">成功回执</option><option value="proposal-lost">提案写入后丢失回执</option><option value="confirm-lost">确认写入后丢失回执</option><option value="403">提案返回 403</option><option value="409">提案返回 409</option></Select></Field><Field label="提案读取情景"><Select value={state.read} onChange={event=>{state.read=event.target.value as Fixture['read'];save();}}><option value="match">精确匹配</option><option value="empty">空记录</option><option value="404">读取 404</option></Select></Field><p>提案 POST：{state.proposalPosts} · 确认 POST：{state.confirmPosts} · GET：{state.gets} · 草稿修订：{state.business.revision}</p><div className="filter-bar"><Button onClick={()=>setOpen(true)}>打开节点角色编辑器</Button><Button variant="secondary" onClick={()=>{state.rolesAvailable=!state.rolesAvailable;save();}}>切换新角色可用性</Button><Button variant="secondary" onClick={()=>{state.denied=!state.denied;save();}}>切换当前权限</Button><Button variant="secondary" onClick={()=>{state.actor=state.actor===id(3)?id(4):id(3);save();accessToken.accept('synthetic-other-actor',3600);}}>切换操作者</Button><Button variant="secondary" onClick={()=>{accessToken.rotate('synthetic-renewal',3600,accessToken.credentialSnapshot());save();}}>同一人员续期</Button><Button variant="secondary" onClick={()=>{state=fresh(state.sample+1);save();}}>新建合成样本（保留旧未知记录）</Button></div>{open&&<RuntimeRoleEditor business={state.business} nodeId="handle" onClose={()=>setOpen(false)} onSaved={save}/>}</main>;}
createRoot(document.getElementById('root')!).render(<FixtureApp/>);
