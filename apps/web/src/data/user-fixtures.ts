import type { InteractionSchema,RecordModel } from './contracts';
/** A synthetic formal-screen example, not a production Business schema or a page constant. */
const application:InteractionSchema={title:'采购申请确认',summaryFields:['subject','quantity','amount','supplier','purpose'],fields:[
  {key:'subject',label:'采购物品',type:'text',required:true,value:'笔记本电脑'},
  {key:'quantity',label:'数量',type:'number',required:true,integer:true,min:1,max:1000000,value:3},
  {key:'unit_price',label:'单价',type:'number',required:true,precision:2,min:0.01,max:1000000000,value:8000},
  {key:'amount',label:'总金额（自动）',type:'number',readonly:true,precision:2,compute:{operation:'multiply',fields:['quantity','unit_price']}},
  {key:'purpose',label:'用途说明',type:'text',required:true,value:'研发测试与日常办公'},
  {key:'supplier',label:'供应商',type:'select',required:true,options:['华星办公设备（已验证示例）'],value:'华星办公设备（已验证示例）'},
  {key:'phone',label:'联系人手机号',type:'text',required:true,pattern:'^1[3-9][0-9]{9}$',value:'13800000001'},
],columns:['校验项','状态'],rows:[['字段完整性','确认前校验'],['业务执行','等待明确确认']],actionLabel:'确认提交申请'};
export function enrichUserFixtures(records:RecordModel[]):RecordModel[]{return records.map(original=>{const record=['biz1','biz2','biz3','biz1-draft','agent1','agent2','agent1-draft'].includes(original.id)?{...original,fields:{...original.fields,owner_id:'u1'}}:original;return record.id==='cap1'?{...record,fields:{...record.fields,interaction_schema:JSON.stringify(application),approval_assignee:'u2',approval_role:'br2',preview_intents:'["申请","采购","办理"]'}}:record.id==='agent1'?{...record,fields:{...record.fields,preview_default_capability:'cap1'}}:record;});}
