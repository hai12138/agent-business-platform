/** Real components/controller/client, finite synthetic HTTP only; never forwards a request. */
import {useState} from 'react';
import {createRoot} from 'react-dom/client';
import {accessToken} from '../src/data/access';
import type {HumanIdentityBinding} from '../src/data/security-directory';
import {RealSecurityDirectories} from '../src/features/RealSecurityDirectories';
import {Alert,Button,Field,Select} from '../src/ui/components';
import '../src/styles.css';
import '../src/ui/foundation.css';
import '../src/ui/motion.css';
import '../src/ui/workspaces.css';
import '../src/ui/responsive.css';
const id=(n:number)=>'a8b10000-0000-4000-8000-'+String(n).padStart(12,'0');
const provider=id(1),actors=[id(2),id(3)],issuer='https://synthetic-identity.invalid/realm',time='2026-11-01T00:00:00Z',key='abp.fixture.manual-binding.v1';
const cases=['success','lost','reject','conflict'] as const;
type Case=typeof cases[number];
interface Fixture {mode:Case;readMode:'match'|'empty'|'403'|'404';actor:number;posts:number;gets:number;bindingGets:number;sample:number;rows:HumanIdentityBinding[]}
const raw=sessionStorage.getItem(key);
const fixture:Fixture=raw?JSON.parse(raw):{mode:'success',readMode:'match',actor:0,posts:0,gets:0,bindingGets:0,sample:0,rows:[]};
const target=()=>id(100+fixture.sample*10+cases.indexOf(fixture.mode));
let notify=()=>{};
function save(){sessionStorage.setItem(key,JSON.stringify(fixture));notify();}
function json(value:unknown,status=200){return new Response(JSON.stringify(value),{status,headers:{'Content-Type':'application/json'}});}
window.fetch=async(input,init)=>{
 const url=new URL(typeof input==='string'?input:input instanceof URL?input.href:input.url,location.origin),path=url.pathname,method=init?.method??'GET';
 if(url.origin!==location.origin||!path.startsWith('/api/v1/'))throw new Error('Synthetic fixture forbids real network requests');
 if(method==='GET'){fixture.gets++;if(path.endsWith('/identity-bindings'))fixture.bindingGets++;save();}
 if(path==='/api/v1/access/session'&&method==='GET')return json({subject_id:actors[fixture.actor],subject_type:'human',policy_version:1});
 if(path==='/api/v1/access/decisions'&&method==='POST'){
  const request=JSON.parse(String(init?.body));return json({...request,resource_id:request.resource_id??null,subject_id:actors[fixture.actor],subject_type:'human',policy_version:1,decision:'allow',decision_code:'allowed',reason:'Synthetic permission only',trace_id:id(9),timestamp:time});
 }
 const user={id:target(),status:'enabled',principal_kind:'human',created_at:time,updated_at:time};
 if(path==='/api/v1/platform-users'&&method==='GET')return json([user]);
 if(path==='/api/v1/platform-user-account-labels'&&method==='GET')return json({items:url.searchParams.getAll('user_id').map(platform_user_id=>({platform_user_id,status:'available',username:'合成目标人员'}))});
 if(path==='/api/v1/platform-users/'+target()&&method==='GET')return json(user);
 if(path==='/api/v1/identity-providers'&&method==='GET')return json({items:[{id:provider,name:'合成已注册身份源',issuer,status:'enabled',created_at:time,updated_at:time}],next_offset:null});
 if(path==='/api/v1/platform-users/'+target()+'/identity-bindings'){
  if(method==='GET'){
   if(fixture.readMode==='403'||fixture.readMode==='404')return json({code:'access_denied'},Number(fixture.readMode));
   return json({items:fixture.readMode==='empty'?[]:fixture.rows.filter(row=>row.platform_user_id===target()),next_offset:null});
  }
  if(method==='POST'){
   const body=JSON.parse(String(init?.body));fixture.posts++;save();
   if(Object.keys(body).sort().join(',')!=='issuer,subject'||body.issuer!==issuer||typeof body.subject!=='string'||!body.subject.trim())return json({code:'invalid'},422);
   if(fixture.mode==='reject')return json({code:'access_denied'},403);
   if(fixture.mode==='conflict'||fixture.rows.some(row=>row.identity_provider_id===provider&&row.subject===body.subject))return json({code:'identity_conflict'},409);
   const binding:HumanIdentityBinding={id:id(1000+fixture.posts+fixture.sample*10),platform_user_id:target(),identity_provider_id:provider,subject:body.subject,status:'enabled',created_at:time,unbound_at:null};
   fixture.rows.push(binding);save();if(fixture.mode==='lost')throw new TypeError('Synthetic lost response after accepted write');return json(binding,201);
  }
 }
 throw new Error('Unexpected synthetic route');
};
accessToken.accept('synthetic-manual-binding-only',3600);
function FixtureApp(){
 const [,update]=useState(0);notify=()=>update(value=>value+1);
 const labels:Record<Case,string>={success:'成功回执',lost:'写入后丢失回执',reject:'提交返回 403',conflict:'提交返回 409'};
 return <main style={{padding:'clamp(12px,3vw,28px)',maxWidth:1100,margin:'auto'}}>
  <h1>人工身份绑定 · 合成验证</h1><Alert tone="amber">此独立页面全部为合成账号与响应。真实 API、Keycloak、密码和外部网络调用均为 0；不证明真实账号绑定。</Alert>
  <div className="stack"><div className="filter-bar">{cases.map(mode=><Button key={mode} variant={fixture.mode===mode?'primary':'secondary'} onClick={()=>{fixture.mode=mode;fixture.readMode='match';save();accessToken.recheck();}}>{labels[mode]}</Button>)}</div>
   <Field label="绑定 GET 情景"><Select value={fixture.readMode} onChange={event=>{fixture.readMode=event.target.value as Fixture['readMode'];save();}}><option value="match">读取精确匹配</option><option value="empty">读取为空</option><option value="403">读取 403</option><option value="404">读取 404</option></Select></Field>
   <p>绑定 POST：<strong data-testid="binding-post-count">{fixture.posts}</strong> · 绑定 GET：<strong data-testid="binding-get-count">{fixture.bindingGets}</strong> · 所有 GET：<strong>{fixture.gets}</strong></p>
   <p>合成操作者 {fixture.actor===0?'A':'B'}：<code>{actors[fixture.actor]}</code>。可输入精确 subject：<code>{'synthetic-sub-'+fixture.mode+'-'+fixture.sample}</code>。</p>
   <div className="filter-bar"><Button variant="secondary" onClick={()=>{fixture.actor=1-fixture.actor;save();accessToken.accept('synthetic-other-human',3600);}}>切换合成操作者</Button><Button variant="secondary" onClick={()=>{accessToken.rotate('synthetic-renewal',3600,accessToken.credentialSnapshot());save();}}>同一操作者续期</Button><Button variant="secondary" onClick={()=>{fixture.sample++;fixture.rows=[];fixture.posts=0;fixture.gets=0;fixture.bindingGets=0;fixture.readMode='match';save();accessToken.recheck();}}>新建合成样本（保留旧未知记录）</Button></div>
  </div>
  <RealSecurityDirectories key={fixture.mode+':'+fixture.sample} view="bindings"/>
 </main>;
}
createRoot(document.getElementById('root')!).render(<FixtureApp/>);
