import {beforeEach,expect,it,vi} from 'vitest';
import {AgentDetail} from './AgentWorkspace';
import {IntegrationWorkspace,ResourceCatalog,ResourceDetail} from './IntegrationWorkspace';
import {RealAgentDetail} from './RealAgentDetail';
import {RealAgentBuilder} from './RealAgentBuilder';
import {RealModelPolicy} from './RealModelPolicy';
import {RealPluginRegistry} from './RealPluginRegistry';
const h=vi.hoisted(()=>({mode:'api'}));
vi.mock('../data/service',async original=>{const actual=await original<typeof import('../data/service')>();return {...actual,platform:{...actual.platform,modeFor:()=>h.mode}};});
beforeEach(()=>{h.mode='api';});
it.each(['overview','capabilities','knowledge','versions'])('dispatches real Agent %s before preview hooks mount',view=>{const node=AgentDetail({id:'exact-id',view});expect(node.type).toBe(RealAgentDetail);expect(node.props).toEqual({id:'exact-id',view});});
it('preserves existing Agent builder and model-policy dispatch',()=>{expect(AgentDetail({id:'id',view:'builder'}).type).toBe(RealAgentBuilder);expect(AgentDetail({id:'id',view:'model-policy'}).type).toBe(RealModelPolicy);});
it('dispatches both plugin entries through the typed reader before legacy data hooks mount',()=>{
 const catalog=ResourceCatalog({kind:'plugins'}),detail=ResourceDetail({kind:'plugins',id:'exact-id'});
 expect(catalog.type).toBe(IntegrationWorkspace);expect(detail.type).toBe(IntegrationWorkspace);
 expect(IntegrationWorkspace(catalog.props).type).toBe(RealPluginRegistry);
 const node=IntegrationWorkspace(detail.props);expect(node.type).toBe(RealPluginRegistry);expect(node.props.id).toBe('exact-id');
});
it('preserves preview mode without changing its authority',()=>{h.mode='mock';expect(AgentDetail({id:'preview-id'}).type).not.toBe(RealAgentDetail);expect(IntegrationWorkspace({kind:'plugins'}).type).not.toBe(RealPluginRegistry);});
