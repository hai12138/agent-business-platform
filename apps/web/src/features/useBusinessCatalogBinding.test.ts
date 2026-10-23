import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {accessToken} from '../data/access';
import {adaptBusiness, type BusinessModelingRepository} from '../data/business-api';
import type {Requirement} from '../data/business-modeling-contract';
import {DataError,HttpResponseError,type RecordModel} from '../data/contracts';
import {useBusinessCatalogBinding} from './useBusinessCatalogBinding';
const h=vi.hoisted(()=>({slots:[] as unknown[],cursor:0,dirty:false,cleanups:[] as (()=>void)[]}));
vi.mock('react',()=>({
 useState:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]=typeof initial==='function'?initial():initial;return [h.slots[i],(next:unknown)=>{h.slots[i]=typeof next==='function'?next(h.slots[i]):next;h.dirty=true;}];},
 useRef:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]={current:initial};return h.slots[i];},
 useEffect:(effect:()=>()=>void)=>{const i=h.cursor++;if(!(i in h.slots)){h.slots[i]=true;h.cleanups.push(effect());}},
 useSyncExternalStore:(_subscribe:unknown,snapshot:()=>number)=>snapshot(),
}));
vi.mock('../data/service',()=>({platform:{http:{businesses:{}}}}));
const id=(n:number)=>'b0120000-0000-4000-8000-'+String(n).padStart(12,'0');
let record:RecordModel,need:Requirement;
const api={resources:vi.fn(),bindCatalog:vi.fn(),get:vi.fn(),inspection:vi.fn()},saved=vi.fn();
const resource:RecordModel={id:id(4),module:'models',source:'api',name:'模型',description:'',status:'enabled',revision:1,updatedAt:'',links:[],fields:{version:'2',resource_kind:'model'}};
function render(){let value!:ReturnType<typeof useBusinessCatalogBinding>;for(let i=0;i<5;i++){h.cursor=0;h.dirty=false;value=useBusinessCatalogBinding(record,need,saved,api as unknown as BusinessModelingRepository);if(!h.dirty)return value;}throw Error('unstable render');}
function bound(){const blueprint=JSON.parse(String(record.fields.s2_blueprint));blueprint.bindings=[{requirement_id:need.id,reference:{resource_id:resource.id,version:'2'},confirmed_by:id(3),confirmed_at:'2026-10-23T00:00:00Z'}];return {...record,revision:record.revision+1,fields:{...record.fields,s2_blueprint:JSON.stringify(blueprint)}};}
function deferred<T>(){let resolve!:(value:T)=>void;const promise=new Promise<T>(done=>{resolve=done;});return {promise,resolve};}
async function select(){await render().search();render().choose(resource.id);return render();}
beforeEach(()=>{
 h.slots=[];h.cursor=0;h.dirty=false;h.cleanups=[];vi.resetAllMocks();accessToken.accept('synthetic-binding-hook',600);
 need={id:id(5),kind:'model',description:'确认的模型需求',source_node_id:null,origin:'business_interview',confirmed:true,mandatory:true};
 record=adaptBusiness({id:id(1),draft_id:id(2),owner_id:id(3),revision:2,created_at:'2026-10-23T00:00:00Z',updated_at:'2026-10-23T00:00:00Z',blueprint:{schema_version:'1',metadata:{name:'业务',purpose:'引用'},workflow:null,fields:[],ui_fields:[],rules:[],statuses:[],transitions:[],requirements:[need],bindings:[],configuration:{plugins:[],triggers:[],sla:[],notifications:[],metrics:[],views:[]},capabilities:[],permission_policies:[]}});
 api.resources.mockResolvedValue([resource]);api.bindCatalog.mockImplementation(async()=>bound());api.get.mockImplementation(async()=>bound());api.inspection.mockResolvedValue({test:true});
});
afterEach(()=>{h.cleanups.forEach(cleanup=>cleanup());accessToken.clear();});
it('starts unselected, cancels without writing, and ignores stale search after query changes',async()=>{
 expect(render().choice).toBe('');const wait=deferred<RecordModel[]>();api.resources.mockReturnValueOnce(wait.promise);
 const loading=render().search();render().setQuery('新查询');wait.resolve([resource]);await loading;
 expect(render().rows).toEqual([]);expect(render().query).toBe('新查询');
 await select();render().cancel();expect(render().choice).toBe('');expect(api.bindCatalog).not.toHaveBeenCalled();
});
it('makes one write then reads current draft and readiness before success',async()=>{
 const wait=deferred<RecordModel>();api.bindCatalog.mockReturnValueOnce(wait.promise);
 const view=await select(),first=view.confirm();await view.confirm();expect(api.bindCatalog).toHaveBeenCalledTimes(1);
 expect(saved).not.toHaveBeenCalled();wait.resolve(bound());await first;
 expect(api.get).toHaveBeenCalledWith(record.id);expect(api.inspection).toHaveBeenCalledTimes(1);
 expect(render().phase).toBe('done');expect(saved).toHaveBeenCalledTimes(1);
});
it('retains selection through same identity rotation and blocks actions while unavailable',async()=>{
 await select();const credential=accessToken.credentialSnapshot();expect(accessToken.rotate('synthetic-rotated',600,credential)).toBe(true);
 expect(render().choice).toBe(resource.id);accessToken.invalidate();await render().confirm();
 expect(render().choice).toBe(resource.id);expect(api.bindCatalog).not.toHaveBeenCalled();
});
it.each(['business','requirement','revision','identity'] as const)('isolates %s changes from old selections and late responses',async change=>{
 await select();const old=render(),wait=deferred<RecordModel[]>();api.resources.mockReturnValueOnce(wait.promise);const loading=old.search();
 if(change==='business')record={...record,id:id(99)};
 if(change==='requirement')need={...need,id:id(99)};
 if(change==='revision')record={...record,revision:3};
 if(change==='identity')accessToken.accept('another-identity',600);
 expect(render().choice).toBe('');wait.resolve([resource]);await loading;await old.confirm();
 expect(render().rows).toEqual([]);expect(api.bindCatalog).not.toHaveBeenCalled();expect(saved).not.toHaveBeenCalled();
});
it('locks unknown writes across cancellation and revision change until exact readback',async()=>{
 api.bindCatalog.mockRejectedValueOnce(new DataError('network','untrusted detail'));
 await (await select()).confirm();expect(render().phase).toBe('unknown');expect(render().message).not.toContain('untrusted');
 render().cancel();await render().confirm();await render().search();expect(api.bindCatalog).toHaveBeenCalledTimes(1);
 api.get.mockResolvedValueOnce(record);await render().readCurrent();expect(render().phase).toBe('unknown');
 record={...record,revision:3};expect(render().pending).toBe(true);await render().confirm();
 await render().readCurrent();expect(render().phase).toBe('done');expect(saved).toHaveBeenCalledTimes(1);
 expect(api.bindCatalog).toHaveBeenCalledTimes(1);
});
it('requires current inspection even after successful write and never retries it',async()=>{
 api.inspection.mockRejectedValueOnce(new DataError('network','down'));
 await (await select()).confirm();expect(render().phase).toBe('unknown');expect(saved).not.toHaveBeenCalled();
 await render().readCurrent();expect(render().phase).toBe('done');expect(api.bindCatalog).toHaveBeenCalledTimes(1);
});
it.each([403,409,422])('keeps HTTP %s rejection distinct from unknown and requires a fresh selection',async status=>{
 api.bindCatalog.mockRejectedValueOnce(new HttpResponseError(status,status===403?'permission':'conflict','RAW'));
 await (await select()).confirm();expect(render().phase).toBe('stale');expect(render().pending).toBe(false);expect(render().choice).toBe('');
 await render().confirm();expect(api.bindCatalog).toHaveBeenCalledTimes(1);expect(render().message).not.toContain('RAW');
});
it('ignores completed write callbacks after identity replacement or unmount',async()=>{
 const wait=deferred<RecordModel>();api.bindCatalog.mockReturnValueOnce(wait.promise);
 const writing=(await select()).confirm();accessToken.accept('another-identity',600);render();h.cleanups.forEach(cleanup=>cleanup());
 wait.resolve(bound());await writing;expect(api.get).not.toHaveBeenCalled();expect(saved).not.toHaveBeenCalled();
});
