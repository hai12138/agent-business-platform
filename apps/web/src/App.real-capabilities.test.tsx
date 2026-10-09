import {type ReactElement} from 'react';
import {beforeEach,expect,it,vi} from 'vitest';
import {App} from './App';
import {RealCapabilityState} from './features/RealCapabilityState';
import {RealRuntimeTest} from './features/RealRuntimeTest';
import {RealAgentRuntimeTest} from './features/RealAgentRuntimeTest';
import {RealRuntimeList} from './features/RealRuntime';
import {Agents,AgentDetail} from './features/Agents';
import {Models,ModelPolicy} from './features/System';
import {ResourceCatalog,ResourceDetail} from './features/Resources';
import {Roles} from './features/SecurityActions';
const h=vi.hoisted(()=>({location:'/testing/regression',runtime:true}));
vi.mock('./data/oidc',async original=>({...await original<typeof import('./data/oidc')>(),realAccessEnabled:true}));
vi.mock('./ui/router',async original=>({...await original<typeof import('./ui/router')>(),useLocation:()=>h.location}));
vi.mock('./ui/session',()=>({usePreviewActorId:()=>''}));
vi.mock('./data/runtime-client',async original=>({...await original<typeof import('./data/runtime-client')>(),realRuntimeEnabled:()=>h.runtime}));
function content(){const entry=App().props.children as ReactElement;const routes=(entry.type as ()=>ReactElement)();return (routes.props as {children:ReactElement}).children;}
beforeEach(()=>{h.runtime=true;});
it.each(['/testing/regression','/releases','/runtime/traces','/settings/policy','/security/identity-providers','/security/audit','/search?q=a'])('routes %s to a visible status before legacy component mount',path=>{
 h.location=path;expect(content().type).toBe(RealCapabilityState);
});
it.each([['/testing',RealRuntimeTest],['/testing?agent=id',RealAgentRuntimeTest],['/runtime',RealRuntimeList],['/agents',Agents],['/agents/id/builder',AgentDetail],['/agents/id',AgentDetail],['/agents/id/capabilities',AgentDetail],['/agents/id/knowledge',AgentDetail],['/agents/id/versions',AgentDetail],['/resources/plugins',ResourceCatalog],['/resources/plugins/id',ResourceDetail],['/settings/models',Models],['/settings/model-policy',ModelPolicy],['/resources/data-sources',ResourceCatalog],['/resources/capabilities',ResourceCatalog],['/security/platform-roles',Roles]] as const)('keeps the exact supported dispatch for %s',(path,component)=>{
 h.location=path;expect(content().type).toBe(component);
});
