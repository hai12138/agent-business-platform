'use strict';
// Synthetic transport only: no listener, fetch, persisted credential or real provider call.
const {createHash, randomUUID} = require('node:crypto');
const id = n => 'a9150000-0000-4000-8000-' + String(n).padStart(12, '0');
const IDS = Object.freeze(Object.fromEntries(['human1','business','draft','conversation','turn','message','model','credential','instance','task','version','deployment','field','trace','status','policy','participant','human2','service'].map((name,i)=>[name,id(i+1)])));
const origin = 'https://renewal-fixture.invalid';
const CONFIG = Object.freeze({origin,issuer:origin+'/oidc',clientId:'silent-renewal-fixture',redirectUri:origin+'/login'});
const ROUTES = Object.freeze({business:'/businesses/new?analyst='+IDS.conversation,models:'/settings/models?model='+IDS.model,approvals:'/runtime/approvals'});
const oidc = '/oidc/protocol/openid-connect/';
const digest = value => createHash('sha256').update(value).digest('base64url');
const stamp='2026-10-20T00:00:00Z', hash='a'.repeat(64);
const json=(status,value)=>({status,headers:{'content-type':'application/json','cache-control':'no-store'},body:JSON.stringify(value)});
const fail=(status=400,error='invalid_request')=>json(status,{error});
const exact=(value,keys)=>value&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).sort().join(',')===[...keys].sort().join(',');
const fields=(params,required,optional=[])=>required.every(k=>params.has(k))&&[...params.keys()].every(k=>[...required,...optional].includes(k)&&params.getAll(k).length===1);
const safeText=value=>typeof value==='string'&&/^[A-Za-z0-9._~-]{8,512}$/.test(value);
const subjects=Object.freeze({human1:{subject_id:IDS.human1,subject_type:'human',policy_version:1},human2:{subject_id:IDS.human2,subject_type:'human',policy_version:1},service:{subject_id:IDS.service,subject_type:'service',policy_version:1}});

function fixtureData(at) {
  const blueprint={schema_version:'4',metadata:{name:'续期业务（虚构）',purpose:'续期输入观察（虚构）'},
    workflow:null,fields:[],ui_fields:[],rules:[],statuses:[],transitions:[],requirements:[],bindings:[],capabilities:[],permission_policies:[],
    configuration:{plugins:[],triggers:[],sla:[],notifications:[],metrics:[],views:[]},runtime_definition:{human_tasks:[],status_mappings:[]}};
  const business={id:IDS.business,draft_id:IDS.draft,owner_id:IDS.human1,revision:1,blueprint,created_at:stamp,updated_at:stamp};
  const conversation={id:IDS.conversation,owner_id:IDS.human1,business_id:IDS.business,
    request:{name:'续期业务（虚构）',goal:'续期观察（虚构）',channel:'web',idempotency_key:'fixture-start'},
    request_hash:hash,revision:1,status:'active',trace_id:IDS.trace,created_at:stamp,updated_at:stamp};
  const message={id:IDS.message,conversation_id:IDS.conversation,turn_id:IDS.turn,owner_id:IDS.human1,role:'user',text:'已保存说明（虚构）',created_at:stamp};
  const turn={id:IDS.turn,conversation_id:IDS.conversation,owner_id:IDS.human1,business_id:IDS.business,
    request:{expected_conversation_revision:1,expected_business_revision:1,idempotency_key:'fixture-message',text:message.text},
    input_hash:hash,message_id:IDS.message,revision:1,questions:['请补充说明（虚构）。'],proposal_id:null,result_hash:null,
    trace_id:IDS.trace,created_at:stamp,updated_at:stamp,status:'questions',evidence_kind:'test_adapter',job:null};
  const readiness={facts:[],design_ready:false,test_ready:false,production_ready:false,evidence_origin:'synthetic'};
  const resources={state:'missing_dependency',candidates:[],resource:null};
  const model={id:IDS.model,revision:1,selected_revision:1,disabled:false,
    configuration:{name:'续期模型（虚构）',provider:'DeepSeek',model_id:'deepseek-flash',endpoint:'https://api.deepseek.com/chat/completions',type:'Chat',location:'cloud',environment:'TEST',credential_reference:null},
    verification_status:'unverified',credential_status:'unresolved',verified_capabilities:[],runtime_eligible:false,effective:false,
    actor_id:IDS.human1,trace_id:IDS.trace,reason:'续期观察（虚构）',created_at:stamp,updated_at:stamp};
  const credential={registry_id:IDS.model,registry_revision:1,credential_reference:`credential://encrypted/${IDS.human1}/${IDS.credential}`,
    generation:IDS.credential,owner_id:IDS.human1,status:'available',expires_at:null,storage:'encrypted_postgres',test_admission:'unconfigured'};
  const qualification={registry_id:IDS.model,registry_revision:1,credential,test:null,runtime_eligible:false,evidence_kind:null,runtime_blocker:'not_tested'};
  const revealStatus={registry_id:IDS.model,registry_revision:1,generation:IDS.credential,status:'stored',feature_enabled:true,reveal_allowed:true};
  const revealed={registry_id:IDS.model,registry_revision:1,generation:IDS.credential,secret:'SYNTHETIC_REVEAL_ONLY'};
  const offer={offer_hash:hash,offer:{registry_id:IDS.model,registry_revision:1,credential_generation:IDS.credential,
    policy_id:IDS.policy,policy_revision:1,operator_policy_hash:hash,protocol:'deepseek-chat/1',endpoint:model.configuration.endpoint,
    model_id:model.configuration.model_id,currency:'CNY',max_cost_minor_units:1,attempts:1,expires_at:new Date(at+3600000).toISOString(),probe:'Synthetic connection check'}};
  const task={id:IDS.task,instance_id:IDS.instance,engine_task_id:'fixture-task',node_id:'fixture-node',state:'in_progress',
    participants:[{id:IDS.participant,user_id:IDS.human1,placement:'original',state:'active',delegate_id:null,delegated_outcome:null,outcome:null,order:0}],
    candidate_ids:[IDS.human1],pending_command_id:null,revision:1,error_code:null,created_at:stamp,updated_at:stamp};
  const summary={id:IDS.instance,business_id:IDS.business,version_id:IDS.version,deployment_id:IDS.deployment,business_name:'续期业务（虚构）',
    business_status_id:IDS.status,business_status_label:'待审核',workflow_state:'running',integration_status:'succeeded',applicant_id:IDS.human1,revision:1,updated_at:stamp};
  const field={id:IDS.field,label:'备注（虚构）',section:'',field_type:'text',required:false,readonly:false,
    validation:{minimum:null,maximum:null,min_length:null,max_length:200,choices:[]},value:''};
  const interaction={task,summary,node_name:'审核（虚构）',fields:[field],actions:[{action:'approve',enabled:true,confirmation:true,requires_reason:true,requires_input:false,eligible_target_ids:[],failure:null}]};
  const routes=new Map([
    ['/analyst-conversations/'+IDS.conversation,conversation],['/analyst-conversations/'+IDS.conversation+'/messages',[message]],
    ['/analyst-conversations/'+IDS.conversation+'/turns/'+IDS.turn,turn],['/businesses/'+IDS.business,business],
    ['/analyst-conversations/'+IDS.conversation+'/readiness',readiness],['/businesses/'+IDS.business+'/readiness',readiness],
    ['/analyst-conversations/'+IDS.conversation+'/resources/business_role',resources],['/businesses/'+IDS.business+'/resources/business_role',resources],
    ['/businesses/'+IDS.business+'/resources/enterprise_capability',resources],['/model-registry',{items:[model],next_offset:null}],
    ['/model-registry/'+IDS.model+'/revisions',{items:[model],next_offset:null}],['/model-registry/'+IDS.model+'/credential',credential],
    ['/model-registry/'+IDS.model+'/connection-tests/qualification',qualification],['/model-registry/'+IDS.model+'/connection-tests/offer',offer],
    ['/model-registry/'+IDS.model+'/credential/reveal-status',revealStatus],['/human-tasks',{items:[task],next_cursor:null}],
    ['/human-tasks/'+IDS.task+'/interaction',interaction],['/business-instances/'+IDS.instance+'/timeline',{instance_id:IDS.instance,events:[],diagnostics:[]}],
  ]);
  return {routes,revealed};
}

/** Handles each request once. The harness samples frame Date.now after a before hold. */
function createSilentRenewalFixture({expiresIn=300,includeIdToken=false,scenario}={}) {
  if(!Number.isSafeInteger(expiresIn)||expiresIn<2||expiresIn>3600||typeof includeIdToken!=='boolean')throw new Error('invalid fixture options');
  const codes=new Map(),access=new Map(),refreshes=new Map(),hints=new Map(),holds=[],faults=[],requests=[];
  const counts={requests:0,auth:0,tokens:0,refreshes:0,issued:0,sessions:0,decisions:0,reveals:0,reads:0,businessWrites:0,unknown:0,rejected:0};
  const known=new Set([...fixtureData(0).routes.keys()].map(p=>'/api/v1'+p));
  for(const p of ['/access/session','/access/decisions','/platform-user-account-labels','/model-registry/'+IDS.model+'/credential/reveal'])known.add('/api/v1'+p);
  for(const p of ['auth','token','logout'])known.add(oidc+p);
  if(scenario){
    if(typeof scenario.handle!=='function'||!Array.isArray(scenario.paths)||scenario.paths.some(p=>!/^\/api\/v1\/[a-z0-9_/-]+$/.test(p)))throw new Error('invalid synthetic scenario');
    for(const p of scenario.paths)known.add(p);
  }
  let closed=false,loginSubject='human1',refreshOutcome='success';
  function selector(value) {
    if(!exact(value,['method','path'])||!['GET','POST'].includes(value.method)||!known.has(value.path))throw new Error('invalid fixture selector');
    return {...value};
  }
  function issue(subject,at,sessionExpires,denied=false) {
    const access_token='synthetic-access-'+randomUUID(),refresh_token='synthetic-refresh-'+randomUUID();
    const lifetime=Math.min(expiresIn,(sessionExpires-at)/1000);
    access.set(access_token,{subject,expiresAt:at+lifetime*1000,denied});refreshes.set(refresh_token,{subject,expiresAt:sessionExpires});counts.issued++;
    const body={access_token,refresh_token,token_type:'Bearer',expires_in:lifetime};
    if(includeIdToken){body.id_token='synthetic-hint-'+randomUUID();hints.set(body.id_token,at+lifetime*1000);}
    return json(200,body);
  }
  const redirect=values=>({status:302,headers:{location:CONFIG.redirectUri+'?'+new URLSearchParams(values),'cache-control':'no-store'},body:''});
  function processRequest(req,url,headers,at) {
    const path=url.pathname,params=url.searchParams,method=req.method,empty=req.body===undefined||req.body===null||req.body==='';
    const form=()=>headers['content-type']==='application/x-www-form-urlencoded'&&typeof req.body==='string'?new URLSearchParams(req.body):null;
    if(path===oidc+'auth'){
      counts.auth++;
      if(method!=='GET'||!empty||!fields(params,['client_id','redirect_uri','response_type','scope','response_mode','state','code_challenge','code_challenge_method'],['prompt'])
        ||params.get('client_id')!==CONFIG.clientId||params.get('redirect_uri')!==CONFIG.redirectUri||params.get('response_type')!=='code'||params.get('scope')!=='openid'
        ||params.get('response_mode')!=='query'||params.get('code_challenge_method')!=='S256'||!/^[A-Za-z0-9_-]{43}$/.test(params.get('code_challenge'))
        ||!safeText(params.get('state'))||params.has('prompt')&&params.get('prompt')!=='login')return fail();
      const code='synthetic-code-'+randomUUID();codes.set(code,{challenge:params.get('code_challenge'),subject:loginSubject,expiresAt:at+60000});
      return redirect({code,state:params.get('state'),iss:CONFIG.issuer});
    }
    if(path===oidc+'token'){
      counts.tokens++;const data=form();
      if(method!=='POST'||params.size||!data)return fail();
      if(data.get('grant_type')==='authorization_code'){
        if(!fields(data,['grant_type','client_id','redirect_uri','code','code_verifier'])||data.get('client_id')!==CONFIG.clientId||data.get('redirect_uri')!==CONFIG.redirectUri)return fail();
        const code=codes.get(data.get('code')),verifier=data.get('code_verifier');
        if(!code||code.expiresAt<=at||!/^[A-Za-z0-9._~-]{43,128}$/.test(verifier)||digest(verifier)!==code.challenge)return fail(400,'invalid_grant');
        codes.delete(data.get('code'));return issue(code.subject,at,at+3600000);
      }
      if(data.get('grant_type')!=='refresh_token'||!fields(data,['grant_type','client_id','refresh_token'])||data.get('client_id')!==CONFIG.clientId)return fail();
      counts.refreshes++;const retained=refreshes.get(data.get('refresh_token'));
      if(!retained||retained.expiresAt<=at)return fail(400,'invalid_grant');
      refreshes.delete(data.get('refresh_token'));const outcome=refreshOutcome;refreshOutcome='success';
      if(outcome==='network')return {networkError:true};
      if(outcome==='invalid_grant')return fail(400,'invalid_grant');
      if(outcome==='malformed')return json(200,{token_type:'Bearer',expires_in:expiresIn});
      return issue(outcome==='human2'||outcome==='service'?outcome:retained.subject,at,retained.expiresAt,outcome==='candidate_denied');
    }
    if(path===oidc+'logout'){
      const data=method==='GET'&&empty?params:method==='POST'&&!params.size?form():null;
      if(!data||!fields(data,['client_id','post_logout_redirect_uri','state'],method==='POST'?['id_token_hint']:[])
        ||data.get('client_id')!==CONFIG.clientId||data.get('post_logout_redirect_uri')!==CONFIG.redirectUri||!safeText(data.get('state'))
        ||data.has('id_token_hint')&&!(hints.get(data.get('id_token_hint'))>at))return fail();
      codes.clear();access.clear();refreshes.clear();hints.clear();return redirect({state:data.get('state')});
    }
    if(!path.startsWith('/api/v1/')){counts.unknown++;return fail(404,'not_found');}
    const apiPath=path.slice('/api/v1'.length),reveal=apiPath==='/model-registry/'+IDS.model+'/credential/reveal';
    if(method==='POST'&&apiPath==='/access/decisions')counts.decisions++;
    else if(method==='POST'&&reveal)counts.reveals++;
    else if(method!=='GET')counts.businessWrites++;
    else if(apiPath==='/access/session')counts.sessions++;else counts.reads++;
    const token=/^Bearer (\S+)$/.exec(headers.authorization??''),actor=token&&access.get(token[1]);
    if(!actor||actor.expiresAt<=at||actor.denied)return fail(401,'unauthorized');
    if(method==='GET'&&!empty)return fail();
    const fault=faults.findIndex(f=>f.method===method&&f.path===path);
    if(fault>=0){const {outcome}=faults.splice(fault,1)[0];return outcome==='network'?{networkError:true}:fail({unauthorized:401,forbidden:403,unavailable:503}[outcome]);}
    if(apiPath==='/access/session'&&method==='GET')return params.size?fail():json(200,subjects[actor.subject]);
    if(apiPath==='/platform-user-account-labels'&&method==='GET'){
      const ids=params.getAll('user_id');
      if(!ids.length||ids.length>10||params.size!==ids.length||new Set(ids).size!==ids.length||ids.some(v=>!/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/.test(v)))return fail();
      if(actor.subject==='service')return fail(403,'access_denied');
      return json(200,{items:ids.map(platform_user_id=>{const username=platform_user_id===IDS.human1?'fixture-user-one':platform_user_id===IDS.human2?'fixture-user-two':null;return {platform_user_id,username,status:username?'available':'unavailable'};})});
    }
    if(actor.subject!=='human1')return fail(403,'access_denied');
    let body;
    if(!empty){try{body=JSON.parse(req.body);}catch{return fail();}if(headers['content-type']!=='application/json')return fail();}
    if(apiPath==='/access/decisions'&&method==='POST'){
      if(params.size||!exact(body,['action','resource_type',...(body&&Object.hasOwn(body,'resource_id')?['resource_id']:[])]))return fail();
      const actions={model_registry:['read','update','test_connection'],model_credential:['read','provision','use','revoke']};
      if(body.resource_id!==IDS.model||!Object.hasOwn(actions,body.resource_type)||!actions[body.resource_type].includes(body.action))return fail(403,'access_denied');
      return json(200,{...subjects[actor.subject],...body,decision:'allow',decision_code:'policy_allow',reason:'合成测试许可（虚构）',trace_id:IDS.trace,timestamp:new Date(at).toISOString()});
    }
    const data=fixtureData(at);
    // Only a synthetic scenario, after the same bearer/owner/JSON checks as the default fixture.
    const response=scenario?.handle({method,apiPath,params,body,data});if(response)return response;
    if(reveal&&method==='POST'){
      if(params.size||!exact(body,['expected_revision','generation','confirmed'])||body.expected_revision!==1||body.generation!==IDS.credential||body.confirmed!==true)return fail();
      return json(200,data.revealed);
    }
    if(method!=='GET')return fail(403,'write_not_enabled');
    if(!data.routes.has(apiPath)){counts.unknown++;return fail(404,'not_found');}
    const paged=apiPath==='/model-registry'||apiPath.endsWith('/revisions'),resource=apiPath.includes('/resources/');
    if(paged?(!fields(params,['limit','offset'])||params.get('limit')!=='100'||params.get('offset')!=='0'):resource?(!fields(params,['query'])||params.get('query')!==''):params.size!==0)return fail();
    return json(200,data.routes.get(apiPath));
  }
  function handle(req,at) {
    counts.requests++;let url,response;
    try{url=new URL(req.url);}catch{return fail();}
    const method=['GET','POST','PUT','PATCH','DELETE','OPTIONS','HEAD'].includes(req.method)?req.method:'OTHER';
    const path=known.has(url.pathname)?url.pathname:'<unregistered>';
    if(closed)response=fail(503,'fixture_closed');
    else if(!Number.isSafeInteger(at)||at<0||at>8640000000000000-3600000||url.origin!==origin||url.username||url.password||url.hash||method==='OTHER')response=fail();
    else {
      const headers=Object.fromEntries(Object.entries(req.headers??{}).map(([k,v])=>[k.toLowerCase(),v]));
      response=processRequest(req,url,headers,at);
    }
    if(response.networkError||response.status>=400)counts.rejected++;
    if(requests.length<512)requests.push({method,path,status:response.networkError?'network':response.status});
    return response;
  }
  return {
    handle,
    nextLogin(subject){if(closed||!Object.hasOwn(subjects,subject))throw new Error('invalid login control');loginSubject=subject;},
    nextRefresh(outcome){if(closed||!['success','network','invalid_grant','malformed','candidate_denied','human2','service'].includes(outcome))throw new Error('invalid refresh control');refreshOutcome=outcome;},
    failNext(match,outcome){if(closed||faults.length>=16||!['network','unauthorized','forbidden','unavailable'].includes(outcome))throw new Error('invalid failure control');const target=selector(match);if(!target.path.startsWith('/api/v1/'))throw new Error('API failure selector required');faults.push({...target,outcome});},
    holdNext(phase,match){
      if(closed||holds.length>=16||!['before','after'].includes(phase))throw new Error('invalid hold control');
      let release,started;const released=new Promise(resolve=>{release=resolve;}),ready=new Promise(resolve=>{started=resolve;});
      const hold={...selector(match),phase,released,release,started,claimed:false};holds.push(hold);
      return {started:ready,release:()=>{release();const index=holds.indexOf(hold);if(index>=0)holds.splice(index,1);}};
    },
    async wait(phase,req){
      const hold=holds.find(h=>!h.claimed&&h.phase===phase&&h.method===req.method&&h.path===new URL(req.url).pathname);
      if(hold){hold.claimed=true;hold.started();await hold.released;}
    },
    snapshot:()=>({counts:{...counts},requests:requests.map(row=>({...row})),pendingHolds:holds.length}),
    close(){closed=true;for(const hold of holds){hold.started();hold.release();}holds.length=0;faults.length=0;codes.clear();access.clear();refreshes.clear();hints.clear();},
  };
}

async function selfTest() {
  let assertions=0;
  const check=(condition,label)=>{assertions++;if(!condition)throw Object.assign(new Error(label),{fixtureAssertion:true});};
  const fixture=createSilentRenewalFixture(),at=1792454400000,verifier='v'.repeat(43);
  const form=value=>({method:'POST',url:origin+oidc+'token',headers:{'content-type':'application/x-www-form-urlencoded'},body:new URLSearchParams(value).toString()});
  const auth=(extra={})=>({method:'GET',url:origin+oidc+'auth?'+new URLSearchParams({client_id:CONFIG.clientId,redirect_uri:CONFIG.redirectUri,response_type:'code',response_mode:'query',scope:'openid',state:'s'.repeat(43),code_challenge:digest(verifier),code_challenge_method:'S256',...extra})});
  const start=()=>{const response=fixture.handle(auth(),at);check(response.status===302,'auth redirect');const u=new URL(response.headers.location);check(u.searchParams.get('iss')===CONFIG.issuer&&u.searchParams.get('state')==='s'.repeat(43),'callback binding');return u.searchParams.get('code');};
  const exchange=code=>form({grant_type:'authorization_code',client_id:CONFIG.clientId,redirect_uri:CONFIG.redirectUri,code_verifier:verifier,code});
  const refresh=value=>form({grant_type:'refresh_token',client_id:CONFIG.clientId,refresh_token:value});
  const json=response=>JSON.parse(response.body);
  const request=(token,path='/access/session',method='GET',body)=>({method,url:origin+'/api/v1'+path,headers:{authorization:'Bearer '+token,'content-type':'application/json'},...(body===undefined?{}:{body:JSON.stringify(body)})});
  const code=start(),grant=exchange(code);
  for(const [key,value] of [['code_verifier','x'.repeat(43)],['client_id','wrong'],['redirect_uri',origin+'/other']]){
    const bad=new URLSearchParams(grant.body);bad.set(key,value);check(fixture.handle({...grant,body:bad.toString()},at).status===400,'invalid grant binding');
  }
  const issued=json(fixture.handle(grant,at));check(issued.token_type==='Bearer'&&issued.expires_in===300,'valid code exchange');
  check(fixture.handle(grant,at).status===400,'single use code');
  check(fixture.handle(request(issued.access_token),at+299999).status===200,'original expiry before');
  check(fixture.handle(request(issued.access_token),at+300000).status===401,'original expiry equality');
  check(fixture.handle(request('unknown'),at).status===401,'unknown bearer');
  const next=json(fixture.handle(refresh(issued.refresh_token),at+200000));
  check(fixture.handle(refresh(issued.refresh_token),at+200001).status===400,'single use refresh');
  check(json(fixture.handle(request(next.access_token),at+200001)).subject_id===IDS.human1,'refresh subject');
  check(fixture.handle({...auth(),url:auth().url+'&scope=openid'},at).status===400,'duplicate auth key');
  check(fixture.handle(auth({extra:'unexpected'}),at).status===400,'extra auth key');
  check(fixture.handle({...grant,body:grant.body+'&extra=unexpected'},at).status===400,'extra token key');
  for(const badAt of [NaN,Infinity,-1,8640000000000000])check(fixture.handle(request(next.access_token),badAt).status===400,'finite request clock');
  for(const subject of ['human2','service']){
    fixture.nextLogin(subject);const other=json(fixture.handle(exchange(start()),at));
    const session=json(fixture.handle(request(other.access_token),at));check(session.subject_id===IDS[subject]&&session.subject_type===(subject==='service'?'service':'human'),'token bound subject');
    check(fixture.handle(request(other.access_token,'/businesses/'+IDS.business),at).status===403,'owner isolation');
  }
  check(json(fixture.handle(request(next.access_token),at+200001)).subject_id===IDS.human1,'old token independence');
  const api=path=>json(fixture.handle(request(next.access_token,path),at+200001));
  const business=api('/businesses/'+IDS.business),conversation=api('/analyst-conversations/'+IDS.conversation),turn=api('/analyst-conversations/'+IDS.conversation+'/turns/'+IDS.turn);
  check(conversation.business_id===business.id&&turn.conversation_id===conversation.id&&turn.owner_id===business.owner_id&&turn.status==='questions'&&turn.job===null,'business linked terminal DTO');
  const model=api('/model-registry?limit=100&offset=0').items[0],qualification=api('/model-registry/'+IDS.model+'/connection-tests/qualification');
  check(Object.keys(model).length===15&&!model.effective&&!model.runtime_eligible&&qualification.test===null&&qualification.credential.owner_id===IDS.human1,'model closed DTO');
  const offer=api('/model-registry/'+IDS.model+'/connection-tests/offer');check(Object.keys(offer).length===2&&Object.keys(offer.offer).length===14&&Date.parse(offer.offer.expires_at)===at+200001+3600000,'clock based offer');
  for(const path of fixtureData(at).routes.keys()){const query=path==='/model-registry'||path.endsWith('/revisions')?'?limit=100&offset=0':path.includes('/resources/')?'?query=':'';check(fixture.handle(request(next.access_token,path+query),at+200001).status===200,'registered read DTO');}
  check(exact(qualification.credential,['registry_id','registry_revision','credential_reference','generation','owner_id','status','expires_at','storage','test_admission'])&&Object.keys(api('/model-registry/'+IDS.model+'/credential/reveal-status')).length===6,'closed credential DTO');
  const interaction=api('/human-tasks/'+IDS.task+'/interaction');check(interaction.task.instance_id===interaction.summary.id&&interaction.fields[0].id===IDS.field&&interaction.actions[0].requires_reason,'runtime linked DTO');
  const labels=api('/platform-user-account-labels?user_id='+IDS.human2+'&user_id='+id(999));check(labels.items[0].username==='fixture-user-two'&&labels.items[1].username===null,'closed labels');
  const decision={action:'read',resource_type:'model_registry',resource_id:IDS.model};
  check(json(fixture.handle(request(next.access_token,'/access/decisions','POST',decision),at+200001)).resource_id===IDS.model,'decision exact echo');
  check(fixture.handle(request(next.access_token,'/access/decisions','POST',{...decision,extra:true}),at+200001).status===400,'decision closed body');
  check(fixture.handle(request(next.access_token,'/access/decisions','POST',{...decision,action:'unknown'}),at+200001).status===403,'decision closed action');
  const reveal='/model-registry/'+IDS.model+'/credential/reveal',body={expected_revision:1,generation:IDS.credential,confirmed:true};
  check(Object.keys(json(fixture.handle(request(next.access_token,reveal,'POST',body),at+200001))).length===4,'reveal closed DTO');
  check(fixture.handle(request(next.access_token,reveal,'POST',{...body,confirmed:false}),at+200001).status===400,'reveal exact confirmation');
  check(fixture.handle(request(next.access_token,'/human-tasks/'+IDS.task+'/actions','POST',{}),at+200001).status===403,'business write denied');
  check(fixture.handle(request(next.access_token,'/missing'),at+200001).status===404,'unknown route denied');
  check(fixture.handle(request(next.access_token,'/model-registry?limit=100&offset=0&limit=100'),at+200001).status===400,'duplicate API query');
  for(const outcome of ['network','invalid_grant','malformed','candidate_denied','human2','service']){
    fixture.nextLogin('human1');const login=json(fixture.handle(exchange(start()),at));fixture.nextRefresh(outcome);
    const result=fixture.handle(refresh(login.refresh_token),at+1);
    if(outcome==='network')check(result.networkError===true,'network failure');
    else if(outcome==='invalid_grant')check(result.status===400,'invalid grant failure');
    else if(outcome==='malformed')check(result.status===200&&json(result).access_token===undefined,'malformed response');
    else {const candidate=json(result),session=fixture.handle(request(candidate.access_token),at+1);check(outcome==='candidate_denied'?session.status===401:json(session).subject_id===IDS[outcome],'candidate outcome');check(fixture.handle(request(login.access_token),at+1).status===200,'candidate failure isolated');}
    check(fixture.handle(refresh(login.refresh_token),at+2).status===400,'failed refresh consumed');
  }
  const before=fixture.holdNext('before',{method:'POST',path:oidc+'token'}),held=refresh(next.refresh_token),wait=fixture.wait('before',held);await before.started;
  const prior=fixture.snapshot().counts.issued;before.release();await wait;const late=fixture.handle(held,at+400000);check(fixture.snapshot().counts.issued===prior+1,'before hold issues once');
  const after=fixture.holdNext('after',{method:'POST',path:oidc+'token'}),pending=fixture.wait('after',held);await after.started;after.release();await pending;
  check(fixture.handle(request(json(late).access_token),at+700000).status===401&&fixture.snapshot().counts.issued===prior+1,'after hold keeps original expiry');
  const counts=fixture.snapshot().counts;check(counts.decisions===3&&counts.reveals===2&&counts.businessWrites===1&&counts.refreshes>0,'separate counters');
  const evidence=JSON.stringify(fixture.snapshot());check(!evidence.includes(issued.access_token)&&!evidence.includes(verifier)&&!evidence.includes('SYNTHETIC_REVEAL_ONLY')&&!evidence.includes('?'),'sanitized evidence');
  fixture.failNext({method:'GET',path:'/api/v1/access/session'},'unauthorized');check(fixture.handle(request(next.access_token),at+200001).status===401&&fixture.handle(request(next.access_token),at+200001).status===200,'one shot API refusal');
  const logout={client_id:CONFIG.clientId,post_logout_redirect_uri:CONFIG.redirectUri,state:'logout-state'};
  const loggedOut=fixture.handle({method:'GET',url:origin+oidc+'logout?'+new URLSearchParams(logout)},at);
  check(loggedOut.status===302&&new URL(loggedOut.headers.location).search==='?state=logout-state','logout state callback');
  check(fixture.handle(request(next.access_token),at+200001).status===401,'logout revokes');
  const post=fixture.handle({method:'POST',url:origin+oidc+'logout',headers:{'content-type':'application/x-www-form-urlencoded'},body:new URLSearchParams(logout).toString()},at);check(post.status===302,'form logout');
  const hinted=createSilentRenewalFixture({includeIdToken:true});const hintCode=new URL(hinted.handle(auth({prompt:'login'}),at).headers.location).searchParams.get('code');
  const hintLogin=json(hinted.handle(exchange(hintCode),at)),hintNext=json(hinted.handle(refresh(hintLogin.refresh_token),at+200000));
  const hintLogout=hint=>({method:'POST',url:origin+oidc+'logout',headers:{'content-type':'application/x-www-form-urlencoded'},body:new URLSearchParams({...logout,id_token_hint:hint}).toString()});
  check(hinted.handle(hintLogout(hintLogin.id_token),at+300000).status===400,'old hint original expiry');
  check(hinted.handle(hintLogout(hintNext.id_token),at+300000).status===302,'issued hint form logout');hinted.close();
  const closing=fixture.holdNext('before',{method:'GET',path:'/api/v1/access/session'}),closed=fixture.wait('before',request('unknown'));await closing.started;fixture.close();await closed;
  check(fixture.handle(auth(),at).status===503,'closed fixture');return assertions;
}
module.exports={createSilentRenewalFixture,CONFIG,IDS,ROUTES};
if(require.main===module&&process.argv.includes('--self-test'))selfTest().then(count=>process.stdout.write('PASS: '+count+' synthetic assertions\n')).catch(error=>{process.stderr.write('FAIL: '+(error.fixtureAssertion?error.message:'synthetic fixture failure')+'\n');process.exitCode=1;});
