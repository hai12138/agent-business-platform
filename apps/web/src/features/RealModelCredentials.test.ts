import {createElement} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {afterEach,describe,expect,it,vi} from 'vitest';
import {accessToken} from '../data/access';
import {credentialTargetAllows,type CredentialState} from '../data/model-credentials';
import type {MetadataRecord,ModelConfiguration} from '../data/model-governance';
import {CredentialControls,RealModelCredentials} from './RealModelCredentials';
import {RealModelRegistry} from './RealModelRegistry';

const reads=vi.hoisted(()=>({rows:[] as unknown[]}));
vi.mock('./RuntimeInteraction',()=>({useRuntimeRead:()=>({data:reads.rows,loading:false,error:null,reload:()=>{}})}));
const id='a6600000-0000-4000-8000-000000000001',generation='a6600000-0000-4000-8000-000000000002',owner='a6600000-0000-4000-8000-000000000003';
const row:MetadataRecord<ModelConfiguration>={id,revision:2,selected_revision:2,disabled:true,configuration:{name:'Synthetic disabled model',provider:'metadata',model_id:'synthetic',endpoint:'https://model.invalid',type:'Chat',location:'cloud',environment:'TEST',credential_reference:null},verification_status:'unverified',credential_status:'unresolved',verified_capabilities:[],runtime_eligible:false,effective:false,actor_id:owner,trace_id:owner,reason:'synthetic',created_at:'2026-10-08T01:00:00Z',updated_at:'2026-10-08T01:00:00Z'};
const state:CredentialState={registry_id:id,registry_revision:2,generation,owner_id:owner,credential_reference:'credential://test-memory/'+id+'/'+generation,status:'unavailable',expires_at:'2026-10-08T01:30:00Z',storage:'process_memory',test_admission:'unconfigured'};
const noop=()=>{};
const controls={row,state,busy:false,loading:false,readable:true,writable:true,registryUpdate:true,revoke:true,secureEntry:true,hasSecret:true,reason:'revoke',mustRefresh:false,onCommand:noop,onRead:noop};
function buttonDisabled(markup:string,label:string){
  const button=markup.match(new RegExp('<button([^>]*)>'+label+'</button>'));
  expect(button,'button must be present: '+label).not.toBeNull();return button![1].includes('disabled=""');
}
afterEach(()=>{reads.rows=[];accessToken.clear();});

describe('disabled TEST model credential controls',()=>{
  it('keeps unified metadata editing reachable for a disabled current TEST revision without the removed credential panel',()=>{
    reads.rows=[row];const markup=renderToStaticMarkup(createElement(RealModelRegistry,{id}));
    expect(buttonDisabled(markup,'编辑配置')).toBe(false);
    expect(markup).toContain('此模型已停用，不能发起连接测试');
    expect(markup).not.toContain('API 密钥与连接测试');
  });
  it.each([{selected_revision:1},{configuration:{...row.configuration,environment:'PROD' as const}}])('keeps historical and PROD targets out of credential actions %o',patch=>{
    const target={...row,...patch};reads.rows=[target];const markup=renderToStaticMarkup(createElement(RealModelRegistry,{id}));
    expect(credentialTargetAllows(target,'read')).toBe(false);
    expect(buttonDisabled(markup,'编辑配置')).toBe(false);
    expect(markup).not.toContain('API 密钥与连接测试');
  });
  it('renders enabled read and revoke alongside disabled provision for the retained unavailable binding',()=>{
    const markup=renderToStaticMarkup(createElement(CredentialControls,controls));
    expect(buttonDisabled(markup,'读取凭据状态')).toBe(false);expect(buttonDisabled(markup,'撤销当前凭据')).toBe(false);
    expect(buttonDisabled(markup,'保存为临时凭据引用')).toBe(true);
  });
  it('does not require provision/use availability to revoke a retained credential',()=>{
    const markup=renderToStaticMarkup(createElement(CredentialControls,{...controls,writable:false,hasSecret:false,secureEntry:false}));
    expect(buttonDisabled(markup,'撤销当前凭据')).toBe(false);expect(buttonDisabled(markup,'读取凭据状态')).toBe(false);
  });
  it.each([{readable:false},{registryUpdate:false},{revoke:false},{mustRefresh:true},{reason:''}])('still requires independent authority and a current explicit revocation %o',patch=>{
    const markup=renderToStaticMarkup(createElement(CredentialControls,{...controls,...patch}));
    expect(buttonDisabled(markup,'撤销当前凭据')).toBe(true);
  });
  it.each([{selected_revision:1},{configuration:{...row.configuration,environment:'PROD' as const}}])('does not let optimistic permission hints open historical/PROD operations %o',patch=>{
    const markup=renderToStaticMarkup(createElement(CredentialControls,{...controls,row:{...row,...patch}}));
    for(const label of ['读取凭据状态','撤销当前凭据','保存为临时凭据引用'])expect(buttonDisabled(markup,label)).toBe(true);
  });
  it('shows the validity boundary and keeps password/test controls disabled',()=>{
    const markup=renderToStaticMarkup(createElement(RealModelCredentials,{row,generation:accessToken.snapshot(),onChanged:noop,onReload:noop,onClose:noop}));
    expect(markup).toContain("临时凭据有效期 30 分钟，服务重启后需重新填写。");expect(markup).toContain('模型已停用');
    expect(markup).toMatch(/<input[^>]*type="password"[^>]*disabled=""/);
    expect(buttonDisabled(markup,'连接测试（待确认）')).toBe(true);
    expect(markup).toContain('平台登录密码不是 API 密钥');
    expect(markup).not.toContain('内存最长');expect(markup).toContain('测试准入状态尚未确认');expect(markup).not.toContain('尚未配置测试准入');expect(markup).not.toContain('模型菜单权限覆盖测试环境模型');expect(markup).not.toContain('替换已有凭据还需');
    expect(markup).toContain('aria-label="录入 API 密钥"');expect(markup).toContain('供应商：metadata · 模型 ID：synthetic');
    expect(markup).toContain("结果仅适用于当前配置与凭据版本。");expect(markup).not.toContain('API Key');
  });
});
