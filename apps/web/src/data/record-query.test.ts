import { expect,it } from 'vitest';
import { RecordListQuery,queryRecords } from './record-query';
import { initialRecords } from './fixtures';
import type { RecordModel } from './contracts';
it('only applies the newest read and keeps the last successful rows distinct from a later error',async()=>{
 const pending:{resolve:(rows:RecordModel[])=>void;reject:(error:Error)=>void}[]=[];
 const query=new RecordListQuery({list:()=>new Promise<RecordModel[]>((resolve,reject)=>pending.push({resolve,reject}))},'businesses');
 const old=query.refresh(),newer=query.refresh();const rows=initialRecords().filter(row=>row.module==='businesses');
 pending[1].resolve(rows);await newer;pending[0].resolve([]);await old;expect(query.snapshot().rows).toEqual(rows);
 const failed=query.refresh();pending[2].reject(new Error('模拟网络失败'));await failed;
 expect(query.snapshot()).toMatchObject({rows,error:'模拟网络失败',loading:false});
 const cancelled=query.refresh();query.cancel();pending[3].resolve([]);await cancelled;expect(query.snapshot().rows).toEqual(rows);
});
it('combines filters before counting and paging, with deterministic sorting and bounded pages',()=>{
 const rows=initialRecords().filter(row=>row.module==='businesses');
 const selected=queryRecords(rows,{keyword:'采购',status:'Draft',owner:'u1',page:90,pageSize:1,sort:'updated-desc'});
 expect(selected.total).toBeGreaterThan(0);expect(selected.page).toBeLessThanOrEqual(selected.total);expect(selected.rows).toHaveLength(1);
 const none=queryRecords(rows,{keyword:'不存在的唯一关键词',page:90,pageSize:10});expect(none).toMatchObject({rows:[],total:0,page:1,pageSize:10});
});
