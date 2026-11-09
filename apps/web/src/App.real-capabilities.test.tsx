import { RealOperations } from './features/RealOperations';
import { RealReleaseCenter } from './features/RealReleaseCenter';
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
import {RealSecurityDirectories} from './features/RealSecurityDirectories';
import {RealResourceGovernance} from './features/RealResourceGovernance';
import {IntegrationIdentities} from './features/IntegrationIdentities';
const h=vi.hoisted(()=>({location:'/testing/regression',runtime:true}));
vi.mock('./data/oidc',async original=>({...await original<typeof import('./data/oidc')>(),realAccessEnabled:true}));
vi.mock('./ui/router',async original=>({...await original<typeof import('./ui/router')>(),useLocation:()=>h.location}));
vi.mock('./ui/session',()=>({usePreviewActorId:()=>''}));
vi.mock('./data/runtime-client',async original=>({...await original<typeof import('./data/runtime-client')>(),realRuntimeEnabled:()=>h.runtime}));
function content(){const entry=App().props.children as ReactElement;const routes=(entry.type as ()=>ReactElement)();return (routes.props as {children:ReactElement}).children;}
beforeEach(()=>{h.runtime=true;});
it.each(['/testing/regression'])('routes %s to a visible status before legacy component mount',path=>{
 h.location=path;expect(content().type).toBe(RealCapabilityState);
});
it.each([['/settings/policy','policies',undefined],['/search?q=a','search',undefined],['/resources/assets','assets',undefined],['/resources/assets/asset-id','assets','asset-id'],['/resources/dependencies','dependencies',undefined]] as const)('mounts the real resource governance at %s',(path,mode,id)=>{
 h.location=path;const node=content();expect(node.type).toBe(RealResourceGovernance);expect(node.props).toMatchObject({mode,...(id?{id}:{})});
});
it.each([
 ['/security/users','users',undefined],['/security/users/human-id','user','human-id'],
 ['/security/organizations','organizations',undefined],['/security/identity-providers','providers',undefined],
 ['/security/identity-bindings','bindings',undefined],
])('mounts the authorized directory at %s with its exact view and selected Human',(path,view,id)=>{
 h.location=path!;const node=content();expect(node.type).toBe(RealSecurityDirectories);
 expect(node.props).toEqual({view,...(id?{id}:{})});
});
it.each([['/testing',RealRuntimeTest],['/testing?agent=id',RealAgentRuntimeTest],['/runtime',RealRuntimeList],['/agents',Agents],['/agents/id/builder',AgentDetail],['/agents/id',AgentDetail],['/agents/id/capabilities',AgentDetail],['/agents/id/knowledge',AgentDetail],['/agents/id/versions',AgentDetail],['/resources/plugins',ResourceCatalog],['/resources/plugins/id',ResourceDetail],['/settings/models',Models],['/settings/model-policy',ModelPolicy],['/settings/integration-identities',IntegrationIdentities],['/resources/data-sources',ResourceCatalog],['/resources/capabilities',ResourceCatalog],['/security/platform-roles',Roles]] as const)('keeps the exact supported dispatch for %s',(path,component)=>{
 h.location=path;expect(content().type).toBe(component);
});

it.each(['/releases','/releases/versions','/releases/channels'])('mounts the typed release center at %s',path=>{h.location=path;expect(content().type).toBe(RealReleaseCenter);});

it.each([['/runtime/traces','runtime'],['/security/audit','audit']])('mounts the real observation service at %s',(path,kind)=>{h.location=path;expect(content().type).toBe(RealOperations);expect(content().props).toEqual({kind});});
