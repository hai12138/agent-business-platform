import {Children,isValidElement,type ReactNode} from 'react';
import {beforeEach,expect,it,vi} from 'vitest';
import {ImpactModal,rediscoverSource} from './IntegrationWorkspace';
import type {RecordModel} from '../data/contracts';
import {Alert,Button} from '../ui/components';
const h=vi.hoisted(()=>({impact:vi.fn(),remove:vi.fn(),deprecate:vi.fn(),discover:vi.fn(),navigate:vi.fn()}));
vi.mock('../data/resource-registry',async original=>({...await original<typeof import('../data/resource-registry')>(),resourceImpact:h.impact,deleteUnusedConnection:h.remove,deprecateResource:h.deprecate,discoverCandidates:h.discover}));
vi.mock('../ui/router',async original=>({...await original<typeof import('../ui/router')>(),navigate:h.navigate}));
beforeEach(()=>vi.clearAllMocks());
function elements(node:ReactNode):{type:unknown;props:Record<string,unknown>}[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode)]:[]);}
it.each(['impact','deprecate','delete','schema'] as const)('stops real %s before any legacy dependency query or mutation',initial=>{
 const record:RecordModel={source:'api',module:'data-sources',id:'a1100000-0000-4000-8000-000000000001',name:'source',status:'active',description:'',updatedAt:'',revision:1,fields:{},links:[]};
 const tree=ImpactModal({record,initial,onClose:vi.fn(),onSaved:vi.fn()}),nodes=elements(tree);
 expect(nodes.find(node=>node.type===Alert)?.props.children).toContain('未取得依赖事实');
 expect(nodes.filter(node=>node.type===Button).map(node=>node.props.children)).toEqual(['返回资源']);
 expect(h.impact).not.toHaveBeenCalled();expect(h.remove).not.toHaveBeenCalled();expect(h.deprecate).not.toHaveBeenCalled();
});

it.each(['api','mock'] as const)('routes source discovery to the correct boundary: %s',async source=>{
 const record:RecordModel={source,module:'data-sources',id:'a1100000-0000-4000-8000-000000000001',name:'source',status:'enabled',description:'',updatedAt:'',revision:1,fields:{},links:[]};
 await rediscoverSource(record);
 expect(h.navigate).toHaveBeenCalledExactlyOnceWith(source==='api'?'/resources/data-sources/'+record.id:'/resources/capabilities');
 expect(h.discover).toHaveBeenCalledTimes(source==='api'?0:1);
});
