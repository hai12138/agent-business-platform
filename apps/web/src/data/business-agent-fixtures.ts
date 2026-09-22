import type { RecordModel, Scalar } from './contracts';
import type { Blueprint } from './business-workspace';
import {procurementGraphs,procurementWorkflowXml} from './business-graph-fixtures';
const fixture = (module: RecordModel['module'], id: string, name: string, status: string, fields: Record<string, Scalar>, description = '', links: string[] = []): RecordModel => ({ module, id, name, status, fields, description, links, revision: 1, source: 'mock', updatedAt: '2026-09-21T08:00:00Z' });
/** Formal Figma demonstration data. Never a Business template or production default. */
export function enrichBusinessAgentFixtures(input: RecordModel[]): RecordModel[] {
  const rows = structuredClone(input);
  for(const row of rows.filter(item=>item.module==='businesses'&&['Missing Dependency','Needs Confirmation'].includes(item.status)))row.status='Draft';
  const platformPolicy=rows.find(row=>row.module==='policies'&&row.fields.scope==='platform');
  if(platformPolicy)platformPolicy.fields={...platformPolicy.fields,data_location:'local',cloud_fallback:false,max_timeout:120};
  const procurement: Blueprint = {
    projections:structuredClone(procurementGraphs),
    nodes: [
      { id: 'request', name: '提交采购申请', kind: 'human', roleConfirmed:true, roleRef: 'br-employee', capabilityRef: '', mode: 'internal', precondition: '字段校验通过' },
      { id: 'department', name: '部门经理审批', kind: 'human', roleConfirmed:true, roleRef: 'br2', capabilityRef: '', mode: 'internal', precondition: '本部门申请，禁止自审批' },
      { id: 'manager', name: '总经理审批', kind: 'human', roleConfirmed:true, roleRef: 'br-general', capabilityRef: '', mode: 'internal', precondition: '金额大于 50,000 元' },
      { id: 'create-order', name: '创建采购订单', kind: 'action', roleConfirmed:true, roleRef: 'br1', capabilityRef: 'cap3', mode: 'external', precondition: '申请已审批，金额与审批快照一致' },
      { id: 'exception', name: '异常人工处理', kind: 'human', roleConfirmed:true, roleRef: 'br1', capabilityRef: '', mode: 'internal', precondition: '审批拒绝 / 异常，或 ERP API 执行失败' },
      { id: 'result', name: '记录 ERP 结果', kind: 'query', roleConfirmed:true, roleRef: 'br1', capabilityRef: 'cap-supplier', mode: 'hybrid', precondition: '可信事件验签、去重、实例关联通过' },
    ],
    fields: [
      { id: 'field-request', name: '申请编号', code: 'requestId', type: 'string', required: true, sensitive: false, nodes: ['request','department','create-order'], validation: '系统生成，沿用同一幂等键' },
      { id: 'field-supplier', name: '供应商', code: 'supplierId', type: 'string', required: true, sensitive: false, nodes: ['request','create-order'], validation: '已通过准入校验' },
      { id: 'field-items', name: '采购物品', code: 'items', type: 'array', required: true, sensitive: false, nodes: ['request','department','create-order'], validation: '至少一项，数量大于零' },
      { id: 'field-amount', name: '采购金额', code: 'amount', type: 'decimal', required: true, sensitive: false, nodes: ['request','department'], validation: '金额大于零，保留两位小数' },
      { id: 'field-contact', name: '联系人手机号', code: 'contactPhone', type: 'string', required: true, sensitive: true, nodes: ['request','result'], validation: '手机号格式不正确，请核对后重试' },
    ],
    requiredKnowledge: ['knowledge1'], extraDependencies: [], permission: '按节点角色、数据范围、当前任务与业务前置条件重新授权', rules: '已审批金额不得被模型改写；外部结果未知先查询再重试', sla: '按业务节点记录处理期限',
  };
  const put = (row: RecordModel) => { if (!rows.some(item => item.id === row.id)) rows.push(row); };
  put(fixture('business-roles','br-employee','员工','enabled',{scope:'enterprise',members:'李四'},'本人业务办理'));
  put(fixture('business-roles','br-general','总经理','enabled',{scope:'enterprise',members:''},'授权范围内高金额审批'));
  put(fixture('capabilities','cap-supplier','查询供应商','Published',{scope:'enterprise',kind:'Query',version:'1.0.0',provider:'ds1',input:'supplierId',output:'supplierId, qualification',verified:true},'已验证的企业查询契约'));
  const biz1 = rows.find(row => row.id === 'biz1');
  if (biz1) { biz1.status = 'Published'; biz1.fields = {...biz1.fields, blueprint: JSON.stringify(procurement), bpmn_xml:procurementWorkflowXml(), rules: procurement.rules, sla: procurement.sla, tests_passed: true, production_approved: true, business_code:'purchase',selected_node:'create-order', role_state:'Confirmed', capability_state:'Confirmed', knowledge_state:'Confirmed'}; biz1.links = ['cap3','cap-supplier','knowledge1']; }
  const draftBlueprint = structuredClone(procurement); draftBlueprint.nodes[1].roleRef = ''; draftBlueprint.nodes[1].roleConfirmed=false; draftBlueprint.extraDependencies = ['budget.query','knowledge-supplier'];
  put(fixture('businesses','biz1-draft','采购业务','Draft',{version:'1.1.0-draft',owner:'张三',business_code:'purchase',selected_node:'create-order',derived_from:'biz1',readiness:'Missing Dependency',blueprint:JSON.stringify(draftBlueprint),bpmn_xml:procurementWorkflowXml(),workflow:procurement.nodes.map(node=>node.name).join(' → '),rules:procurement.rules,sla:procurement.sla,role_ref:'br1',tests_passed:false,production_approved:false},'采购流程草稿；预算与准入知识待补充',['cap3','cap-supplier','knowledge1']));
  const biz2 = rows.find(row => row.id === 'biz2');
  put(fixture('businesses','biz1-ready','采购业务 · 发布候选','Draft',{version:'1.2.0-draft',owner:'合成预览审核人',business_code:'purchase',selected_node:'create-order',derived_from:'biz1',blueprint:JSON.stringify(procurement),bpmn_xml:procurementWorkflowXml(),workflow:procurement.nodes.map(node=>node.name).join(' → '),rules:procurement.rules,sla:procurement.sla,tests_passed:true,production_approved:true,readiness:'Ready',synthetic:true,evidence_source:'formal-f9-preview-fixture',validation_record_id:'business-ready-validation',publication_review_id:'business-ready-review'},'独立合成的已完成验证候选；预置证据不是本轮真实测试或人工审核结果',['cap3','cap-supplier','knowledge1']));
  put(fixture('traces','business-ready-validation','Business 发布候选验证（合成）','success',{kind:'business-validation-fixture',business:'biz1-ready',version:'1.2.0-draft',source_revision:1,synthetic:true,evidence_source:'formal-f9-preview-fixture',environment:'Simulation / Mock',snapshot:'biz1-ready@1|cap-order-ready@1|knowledge1@1.2.0'},'仅供 B12/B15 已就绪状态预览，不代表真实执行或可运行的 Agent 测试用例',['biz1-ready']));
  put(fixture('audit','business-ready-review','business.publication.review.confirmed','success',{target:'biz1-ready',source_revision:1,synthetic:true,evidence_source:'formal-f9-preview-fixture',actor:'preview-reviewer'},'合成预览审核事实；不是用户在本轮作出的生产审核',['biz1-ready']));
  put(fixture('capabilities','cap-order-ready','创建采购订单','Draft',{scope:'business',business:'biz1-ready',code:'purchase.create_order',kind:'Action',version:'1.2.0-draft',input:'requestId, supplierId, items, amount',output:'orderId, status, createdAt, externalReference',permission:'Resource=PurchaseOrder; Action=Create; Scope=当前业务授权范围; Condition=关联申请已审批',precondition:'已审批；金额与审批快照一致；沿用幂等键',execution_binding:'cap3',provider:'ds1',contract_confirmed:true,source_revision:1,synthetic:true,evidence_source:'formal-f9-preview-fixture'},'由合成候选显式声明的对外契约',['biz1-ready','cap3']));
  const procurementDraft=rows.find(row=>row.id==='biz1-draft');
  if(procurementDraft)procurementDraft.fields={...procurementDraft.fields,gap_name:'采购预算查询',gap_node:'budget-query',gap_node_name:'查询预算节点',gap_input:'部门、预算期间',gap_output:'可用余额、币种、更新时间'};
  put(fixture('capabilities','cap-order-draft','创建采购订单','Draft',{scope:'business',business:'biz1-draft',code:'purchase.create_order',kind:'Action',version:'1.1.0-draft',input:'requestId: string（必填）; supplierId: string（必填）; items: array（必填）; amount: number（必填）',output:'orderId, status, createdAt, externalReference',permission:'Resource=PurchaseOrder; Action=Create; Scope=当前业务授权范围; Condition=关联申请已审批',precondition:'已审批；金额与审批快照一致；沿用幂等键',execution_binding:'cap3',provider:'ds1',contract_confirmed:true,source_revision:1},'明确声明的 Business Capability Draft；发布由所属业务门禁控制',['biz1-draft','cap3']));
  if (biz2 && !biz2.fields.blueprint) { const repair = structuredClone(procurement);delete repair.projections; repair.nodes = [{id:'request',name:'提交报修申请',kind:'human',roleRef:'br-employee',capabilityRef:'',mode:'internal',precondition:'必填字段完整'},{id:'process',name:'处理与反馈',kind:'action',roleRef:'br1',capabilityRef:'cap2',mode:'external',precondition:'任务属于当前处理人'}]; repair.requiredKnowledge=[];repair.extraDependencies=['repair-provider'];biz2.fields.blueprint=JSON.stringify(repair); }
  for (const row of rows.filter(item=>item.module==='capabilities'&&item.fields.scope==='business')) {
    const owner = rows.find(item=>item.module==='businesses'&&item.id===row.fields.business);
    if (owner) row.fields = {...row.fields,...(row.status==='Published'?{business_version:String(owner.fields.version)}:{}),source_revision:row.fields.source_revision??owner.revision,code:row.fields.code??row.id,permission:row.fields.permission??'按 Business Permission Policy 授权',precondition:row.fields.precondition??'业务前置条件通过'};
  }
  put(fixture('capabilities','cap-purchase-query','查询采购状态','Published',{scope:'business',kind:'Query',version:'1.0.0',business:'biz1',business_version:'1.0.0',source_revision:1,provider:'ds1',input:'requestId',output:'businessStatus, timeline',code:'purchase.query'},'读取本人或授权范围内的申请状态'));
  const agent1=rows.find(row=>row.id==='agent1');if(agent1){agent1.fields={...agent1.fields,code:'enterprise-service',owner:'张三',interaction:'对话 + 业务表单',policy_source:'继承平台默认',business_ids:JSON.stringify(['biz1']),required_knowledge:JSON.stringify(['knowledge1']),router_confirmed:true};agent1.links=[...new Set([...agent1.links,'cap-purchase-query'])];}
  put(fixture('agents','agent1-draft','企业服务 Agent','Draft',{version:'1.3.0-draft',derived_from:'agent1',code:'enterprise-service',owner:'张三',model:'model1',interaction:'对话 + 业务表单',policy_source:'继承平台默认',business_ids:JSON.stringify(['biz1']),required_knowledge:JSON.stringify(['knowledge1']),router_confirmed:false,strategy:'优先实例上下文；仍有多个候选时进行最小必要澄清'},'多业务统一入口候选版本',['cap1','cap-purchase-query','knowledge1']));
  put(fixture('models','model-vision','本地视觉模型','enabled',{model_id:'demo-vision',type:'Vision',location:'local',environment:'PROD',provider:'示例本地推理服务',verified_capabilities:JSON.stringify(['Vision']),health:'healthy',credential_ref:'credential://demo/vision',context:32000},'图片理解已验证'));
  put(fixture('models','model-reranker','BGE 重排模型','enabled',{model_id:'demo-reranker',type:'Reranker',location:'local',environment:'PROD',provider:'示例本地推理服务',verified_capabilities:JSON.stringify(['Rerank']),health:'healthy',credential_ref:'credential://demo/rerank',context:8000},'重排接口已验证'));
  put(fixture('models','model-cloud','云端通用模型','enabled',{model_id:'demo-cloud',type:'Chat',location:'cloud',environment:'PROD',provider:'示例云端模型服务',verified_capabilities:JSON.stringify(['Chat','Reasoning','ToolCalling']),health:'healthy',credential_ref:'credential://demo/cloud',context:64000},'当前仅本地策略下不可选择'));
  put(fixture('models','model-unverified','测试对话模型','enabled',{model_id:'demo-unverified',type:'Chat',location:'local',environment:'TEST',provider:'示例测试服务',verified_capabilities:'[]',health:'unknown',credential_ref:'credential://demo/test',context:8000},'所需能力尚未验证'));
  for(const [sourceId,publishedId,version] of [['biz2','biz2-published','2.3.0'],['biz3','biz3-published','1.1.0']]){
    const source=rows.find(row=>row.id===sourceId);
    if(source){
      const published:Blueprint={nodes:[{id:'request',name:sourceId==='biz2'?'提交报修申请':'提交合同审批',kind:'human',roleConfirmed:true,roleRef:'br-employee',capabilityRef:'',mode:'internal',precondition:'必填业务字段完整'},{id:'review',name:sourceId==='biz2'?'受理与确认':'审核与归档',kind:'human',roleConfirmed:true,roleRef:'br2',capabilityRef:'',mode:'internal',precondition:'授权范围与任务归属通过，禁止自审批'}],fields:[],requiredKnowledge:[],extraDependencies:[],rules:'以已确认业务字段为事实；人工处理完成后更新实例状态',permission:'按本人申请或当前节点授权范围重新校验',sla:'按业务版本记录处理期限'};
      put({...structuredClone(source),id:publishedId,status:'Published',fields:{...source.fields,version,blueprint:JSON.stringify(published),workflow:published.nodes.map(node=>node.name).join(' → '),readiness:'Ready',tests_passed:true,production_approved:true,source_example:sourceId},links:[]});
    }
  }
  for(const [id,business,name,kind] of [['cap-repair-create','biz2-published','创建报修工单','Action'],['cap-repair-query','biz2-published','查询报修进度','Query'],['cap-contract-submit','biz3-published','提交合同审批','Action'],['cap-contract-query','biz3-published','查询合同状态','Query'],['cap-purchase-order','biz1','创建ERP订单','Action']]){
    const owner=rows.find(row=>row.id===business);put(fixture('capabilities',id,name,'Published',{scope:'business',kind,version:String(owner?.fields.version??'1.0.0'),business,business_version:String(owner?.fields.version??'1.0.0'),source_revision:1,provider:'ds1',input:'requestId',output:'businessStatus, externalReference',code:id,preview_role:kind==='Query'?'员工':'采购专员',preview_scope:kind==='Query'?'本人实例':'授权业务范围',preview_condition:kind==='Query'?'本人或授权实例':'当前任务且业务前置条件通过',preview_result:kind==='Query'?'允许':'不允许',preview_reason:kind==='Query'?'示例范围匹配':'ROLE_MISSING'},'正式发布示例；仅前端预览'));
  }
  const demonstrationDraft=rows.find(row=>row.id==='agent1-draft');if(demonstrationDraft){demonstrationDraft.fields.business_ids=JSON.stringify(['biz1','biz2-published','biz3-published']);demonstrationDraft.links=[...rows.filter(row=>row.module==='capabilities'&&row.fields.scope==='business'&&['biz1','biz2-published','biz3-published'].includes(String(row.fields.business))).map(row=>row.id),'knowledge1'];demonstrationDraft.fields.integration_pending=true;}
  const frozenPolicy=JSON.stringify({fast:'model1',reasoning:'model1',vision:'model-vision',reranker:'model-reranker',fallback:'model1',concurrency:8,rpm:300,tpm:2000000,timeout:45,output:4096,context:65536,retries:1,dailyTokens:3000000,monthlyBudget:3000,dataLocation:'local',cloudFallback:false});
  for(const agent of rows.filter(row=>row.module==='agents'&&['agent1','agent1-draft'].includes(row.id))){agent.fields.model_policy??=frozenPolicy;agent.fields.priority_display??='标准';agent.fields.priority_display_source??='formal-f9-A02-synthetic-display-only';}
  // Synthetic immutable deployment evidence; never rewrites a persisted deployment.
  for(const deployment of rows.filter(row=>row.module==='deployments'&&['deploy1','deploy2'].includes(row.id))){deployment.fields.model_policy_snapshot??=frozenPolicy;deployment.fields.model_policy_override??=JSON.stringify({concurrency:4,timeout:20});}
  const orderContract=rows.find(row=>row.id==='cap-purchase-order');
  if(orderContract){
    const contractInput='requestId, supplierId, items, amount';
    orderContract.fields={...orderContract.fields,input:contractInput,input_schema_source:contractInput,input_schema:JSON.stringify([
      {code:'requestId',type:'string',required:true,meaning:'审批完成的申请编号'},
      {code:'supplierId',type:'string',required:true,meaning:'已通过准入校验的供应商'},
      {code:'items',type:'array',required:true,meaning:'采购物品、数量、单价'},
      {code:'amount',type:'number',required:true,meaning:'采购总金额，不能由模型任意改写'},
    ]),output:'orderId, status, createdAt, externalReference',execution_binding:'cap3',code:'Purchase.CreateOrder',permission:'Resource: PurchaseOrder\nAction: Create\nScope: 当前业务授权范围\nCondition: 关联申请已审批',precondition:'申请状态必须为已审批；金额与审批记录一致；重试使用同一幂等键。',runtime_entry:'采购审批完成后的创建订单节点',success_condition:'ERP 确认创建且返回可追踪订单编号',contract_events:JSON.stringify(['PurchaseOrderCreated','CreateFailed']),exception_policy:'超时先查询状态，不盲目重复写入；超限转人工',synthetic:true,evidence_source:'formal-f9-c01-synthetic-contract'};
  }
  return rows;
}
