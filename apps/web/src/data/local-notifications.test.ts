import {expect,it,vi} from 'vitest';
import {MemoryAccessToken} from './access';
import {HttpResponseError} from './contracts';
import {LocalNotificationClient,type DeploymentNotifications,type NotificationItem} from './local-notifications';
const id=(n:number)=>n.toString().padStart(8,'0')+'-0000-4000-8000-000000000000';
const human={subject_type:'human',subject_id:id(1)};
const store=()=>{const values=new Map<string,string>();return {getItem:(k:string)=>values.get(k)??null,setItem:(k:string,v:string)=>{values.set(k,v);}};};
const deployment:DeploymentNotifications={deployment_id:id(2),business_id:id(3),version_id:id(4),snapshot_hash:'a'.repeat(64),configuration:{bindings:[]},configuration_digest:'b'.repeat(64),runtime:null,recent:[]};
it('recovers an accepted activation after reload using only the original GET receipt',async()=>{
 const storage=store(),request=vi.fn().mockResolvedValueOnce(human).mockRejectedValueOnce(new TypeError('lost')),client=new LocalNotificationClient({request},new MemoryAccessToken(),storage);
 await expect(client.activate(deployment)).rejects.toThrow('lost');const p=client.pending()!;
 await expect(client.activate(deployment)).rejects.toThrow('核实');
 const reloaded=new LocalNotificationClient({request},new MemoryAccessToken(),storage),value={id:id(5),actor_id:human.subject_id,idempotency_key:p.key,deployment_id:id(2),business_id:id(3),version_id:id(4),snapshot_hash:deployment.snapshot_hash,configuration_digest:deployment.configuration_digest};
 request.mockResolvedValueOnce(human).mockResolvedValueOnce(value);
 expect(await reloaded.recover()).toEqual(value);expect(reloaded.pending()).toBeNull();expect(request.mock.calls.filter(c=>c[1]==='POST')).toHaveLength(1);expect(request.mock.calls.at(-1)![0]).toBe('/notification-activation-receipts/'+p.key);
});
it.each(['404','other-actor','wrong-deployment','wrong-key'])('keeps activation locked after %s recovery',async failure=>{
 const request=vi.fn().mockResolvedValueOnce(human).mockRejectedValueOnce(new Error('lost')),client=new LocalNotificationClient({request},new MemoryAccessToken(),store());await expect(client.activate(deployment)).rejects.toThrow();const p=client.pending()!;
 request.mockResolvedValueOnce(failure==='other-actor'?{...human,subject_id:id(9)}:human);
 if(failure==='404')request.mockRejectedValueOnce(new HttpResponseError(404,'not_found','未找到'));
 else if(failure!=='other-actor')request.mockResolvedValueOnce({id:id(5),actor_id:human.subject_id,idempotency_key:failure==='wrong-key'?id(9):p.key,deployment_id:failure==='wrong-deployment'?id(9):id(2),business_id:id(3),version_id:id(4),snapshot_hash:deployment.snapshot_hash,configuration_digest:deployment.configuration_digest});
 await expect(client.recover()).rejects.toThrow();expect(client.pending()?.key).toBe(p.key);expect(request.mock.calls.filter(c=>c[1]==='POST')).toHaveLength(1);
});
it('recovers resource creation without needing an unknown generated resource ID',async()=>{
 const request=vi.fn().mockResolvedValueOnce(human).mockRejectedValueOnce(new Error('lost')),client=new LocalNotificationClient({request},new MemoryAccessToken(),store());await expect(client.createResource('plugin','完成通知')).rejects.toThrow();const p=client.pending()!;
 request.mockResolvedValueOnce(human).mockResolvedValueOnce({manifest_id:id(6),event_id:id(7),idempotency_key:p.key,operation:'create',accepted_revision:1,version:null});await client.recover();expect(request.mock.calls.at(-1)![0]).toBe('/plugin-manifest-creation-receipts/'+p.key);expect(client.pending()).toBeNull();
});
it('requires original read evidence after a lost mark-read response',async()=>{
 const request=vi.fn().mockResolvedValueOnce(human).mockRejectedValueOnce(new Error('lost')),client=new LocalNotificationClient({request},new MemoryAccessToken(),store());
 const value:NotificationItem={intent:{id:id(2),recipient_id:id(1),instance_id:id(3),task_id:id(4),created_at:'2026-11-04T00:00:00Z',state:'queued'},occurrence:{id:id(5),source_event_id:id(6),version_id:id(7),terminal_revision:3},business_name:'测试业务',node_name:'处理',outcome:'完成',read:null,transport:'platform_inbox',external_delivery:false};
 await expect(client.markRead(value)).rejects.toThrow();const p=client.pending()!;
 request.mockResolvedValueOnce(human).mockResolvedValueOnce(value);await expect(client.recover()).rejects.toThrow('尚未确认');expect(client.pending()?.key).toBe(p.key);
 const read={id:id(8),actor_id:id(1),intent_id:id(2),idempotency_key:p.key};request.mockResolvedValueOnce(human).mockResolvedValueOnce({...value,read});expect(await client.recover()).toEqual(read);expect(client.pending()).toBeNull();expect(request.mock.calls.filter(c=>c[1]==='POST')).toHaveLength(1);
});
it('does not submit without persistent request metadata or after replacing the login',async()=>{
 const token=new MemoryAccessToken(),request=vi.fn().mockResolvedValue(human),client=new LocalNotificationClient({request},token);await expect(client.createResource('channel','站内')).rejects.toThrow('尚未提交');expect(request.mock.calls.some(c=>c[1]==='POST')).toBe(false);
 const c=new LocalNotificationClient({request},token,store());request.mockReset().mockResolvedValueOnce(human).mockImplementationOnce(async()=>{token.clear();return {};});await expect(c.createResource('channel','站内')).rejects.toThrow();expect(c.pending()).not.toBeNull();
});

it('notifies every mounted panel when another panel recovers the retained operation',async()=>{
 const request=vi.fn().mockResolvedValueOnce(human).mockRejectedValueOnce(new Error('lost')),client=new LocalNotificationClient({request},new MemoryAccessToken(),store());
 const first=vi.fn(),second=vi.fn(),remove=client.subscribe(first);client.subscribe(second);
 expect(client.pendingSnapshot()).toBe('');await expect(client.createResource('channel','站内')).rejects.toThrow('lost');
 expect(first).toHaveBeenCalledTimes(1);expect(second).toHaveBeenCalledTimes(1);const p=client.pending()!;
 remove();request.mockResolvedValueOnce(human).mockResolvedValueOnce({channel_id:id(6),event_id:id(7),idempotency_key:p.key,operation:'create',accepted_revision:1,version:null});
 await client.recover();expect(client.pendingSnapshot()).toBe('');expect(first).toHaveBeenCalledTimes(1);expect(second).toHaveBeenCalledTimes(2);expect(request.mock.calls.filter(c=>c[1]==='POST')).toHaveLength(1);
});
it('explicit local activation replay keeps the exact original key and body after transaction failure',async()=>{
 const request=vi.fn().mockResolvedValueOnce(human).mockRejectedValueOnce(new Error('lost')),client=new LocalNotificationClient({request},new MemoryAccessToken(),store());await expect(client.activate(deployment)).rejects.toThrow();const p=client.pending()!,original=request.mock.calls.find(c=>c[1]==='POST')![2];
 request.mockResolvedValueOnce(human).mockResolvedValueOnce(deployment).mockResolvedValueOnce({id:id(5),actor_id:p.actor,idempotency_key:p.key,deployment_id:p.deployment,business_id:p.business,version_id:p.version,snapshot_hash:p.snapshot,configuration_digest:p.digest});
 await client.resumeActivation();expect(client.pending()).toBeNull();expect(request.mock.calls.filter(c=>c[1]==='POST')[1][2]).toEqual(original);
});
it('does not replay a local activation under a different actor or deployment snapshot',async()=>{
 const request=vi.fn().mockResolvedValueOnce(human).mockRejectedValueOnce(new Error('lost')),client=new LocalNotificationClient({request},new MemoryAccessToken(),store());await expect(client.activate(deployment)).rejects.toThrow();const p=client.pending();request.mockResolvedValueOnce({...human,subject_id:id(9)});await expect(client.resumeActivation()).rejects.toThrow('原操作人员');request.mockResolvedValueOnce(human).mockResolvedValueOnce({...deployment,snapshot_hash:'c'.repeat(64)});await expect(client.resumeActivation()).rejects.toThrow();expect(client.pending()).toEqual(p);expect(request.mock.calls.filter(c=>c[1]==='POST')).toHaveLength(1);
});
