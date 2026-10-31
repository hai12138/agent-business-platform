/** Only synthetic evidence for isolated client/browser acceptance; no real identifiers. */
import type {BudgetOfferResult,BudgetOfferV2,CoverageReport,LiveCapabilitiesV2,PendingV2,ReceiptV2} from '../../src/data/content-live-v2';
export const id=(n:number)=>'b8930000-0000-4000-8000-'+String(n).padStart(12,'0');
export const actor=id(1),asset=id(2),generation=id(3),key=id(4),business=id(5),requirement=id(6);
export const original='报修单提交后，由调度人员转交给处理人。处理完成后关闭工单。';
export const report:CoverageReport={id:id(7),digest:'a'.repeat(64),asset_id:asset,generation_id:generation,source_revision:3,source_digest:'b'.repeat(64),business_id:business,business_name:'设备报修工单（合成）',business_revision:15,requirements:[{id:requirement,description:'报修单提交后的处理方式'}],quotes:[{id:'c'.repeat(64),source_id:id(8),file_id:id(9),sha256:'d'.repeat(64),start_byte:0,end_byte:new TextEncoder().encode(original).byteLength,text:original}],fidelity:[{source_id:id(8),kind:'exact_bytes'}],created_at:'2026-11-01T00:00:00Z'};
export const caps:LiveCapabilitiesV2={schema_version:'content-live/2',asset_id:asset,environment:'TEST',generation_id:generation,source_revision:3,processing_state:'complete',process_allowed:false,verify_process_allowed:false,retrieve_allowed:true,publish_allowed:true,prepare_publication_allowed:true,blockers:[],current_publication:null};
export const pending:PendingV2={actor,key,asset,generation,operation:'prepare_publication'};
export const receipt=(p=pending,status:ReceiptV2['status']='accepted',result:ReceiptV2['result']=null):ReceiptV2=>({schema_version:'content-live/2',id:id(10),asset_id:p.asset,generation_id:p.generation,operation:p.operation,idempotency_key:p.key,status,diagnostic_code:null,result});
export const prepare={operation:'prepare_publication' as const,expected_revision:3,business_id:business,business_revision:15,requirement_ids:[requirement]};
export function budgetOffer(commandKey=key,query='报修单提交后由谁处理'):BudgetOfferResult&{offer:BudgetOfferV2&{query:string}}{return {offer_digest:'e'.repeat(64),offer:{schema_version:'content-budget-offer/2',actor_id:actor,asset_id:asset,generation_id:generation,purpose:'query_embedding',command_key:commandKey,request_digest:'f'.repeat(64),source_digest:report.source_digest,configuration_digest:'a'.repeat(64),ceiling:{id:id(11),revision:1,sha256:'b'.repeat(64)},binding:{id:id(12),revision:1,sha256:'c'.repeat(64)},model:{registry_id:id(13),revision:1,name:'合成向量模型',provider:'合成模型服务',model_id:'synthetic-embedding',credential_generation:id(14),dimensions:3},classification:'Internal',destinations:[{id:id(15),purpose:'engine',endpoint:'https://localhost:19490'},{id:id(16),purpose:'provider',endpoint:'https://model.example.invalid/v1/embeddings'}],sources:[{file_id:id(9),name:'报修说明（合成）.md',sha256:report.quotes[0].sha256,byte_length:report.quotes[0].end_byte}],query,bounds:{max_requests:1,max_input_bytes:2000,max_tokens:500,max_cost_minor:2,request_max_tokens:500,expires_at:new Date(Date.now()+600000).toISOString()},currency:'CNY',rate_numerator:1,rate_denominator:1000}};}

export function processBudgetOffer(commandKey=key):BudgetOfferResult{const queryOffer=budgetOffer(commandKey);return {...queryOffer,offer:{...queryOffer.offer,purpose:'document_embedding',query:null}};}

/** Predicted mapping only; these fixtures never qualify the selected engine. */
export const mappedHeading='# 设备报修处理说明';
export const mappedSource=mappedHeading+'\n\n'+original+'\n';
export const mappedReport:CoverageReport={...report,digest:'9'.repeat(64),quotes:[
 {...report.quotes[0],id:'8'.repeat(64),text:mappedSource,end_byte:new TextEncoder().encode(mappedSource).byteLength},
],fidelity:[{source_id:id(8),kind:'mapped_markdown',policy:'rc2-md-heading-paragraph-map/1',mapping_digest:'7'.repeat(64),original_bytes:new TextEncoder().encode(mappedSource).byteLength,extracted_bytes:new TextEncoder().encode(mappedSource).byteLength-2}]};
