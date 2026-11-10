import {renderToStaticMarkup} from 'react-dom/server';
import {beforeEach,expect,it,vi} from 'vitest';
import type {MetadataRecord,ModelConfiguration} from '../data/model-governance';
import {readinessKeys,type ProbeReadiness} from '../data/probe-readiness';
import {ModelProbeReadiness} from './ModelProbeReadiness';

const h=vi.hoisted(()=>({capture:false,cursor:0,states:[] as unknown[]}));
vi.mock('react',async original=>{
 const actual=await original<typeof import('react')>();
 return {...actual,useState:(initial:unknown)=>h.capture?[h.states[h.cursor++],vi.fn()]:actual.useState(initial),useRef:(initial:unknown)=>h.capture?{current:initial}:actual.useRef(initial),useEffect:(...args:Parameters<typeof actual.useEffect>)=>h.capture?undefined:actual.useEffect(...args)};
});
vi.mock('../ui/access',()=>({useAccessGrant:()=>false}));
beforeEach(()=>{h.capture=false;h.cursor=0;h.states=[];});
it('explains saved-key expiry in Chinese without changing readiness facts',()=>{
 const row={id:'a8900000-0000-4000-8000-000000000001',revision:3} as MetadataRecord<ModelConfiguration>;
 const value:ProbeReadiness={schema_version:'model-probe-readiness/1',registry_id:row.id,registry_revision:3,credential_status:'available',credential_expires_at:'2099-12-31T00:00:00Z',ready:true,checks:readinessKeys.map(key=>({key,status:'ready',code:'ready'}))};
 const before=structuredClone(value);h.states=[value,'',0,false,undefined,false,'','','','',''];
 h.capture=true;let node;try{node=ModelProbeReadiness({row,generation:1});}finally{h.capture=false;}
 const html=renderToStaticMarkup(node);
 expect(html).toContain('当前密钥到期时间：');expect(html).toContain('配置缺项无需通过反复录入密钥解决。');
 expect(html).toContain('测试权限：已就绪');expect(html).toContain('外发范围：已就绪');expect(html).not.toContain('费用与次数');
 expect(html).not.toContain('当前 Key');expect(value).toEqual(before);
});
