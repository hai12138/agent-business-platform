import type { Module, RecordModel, Scalar } from './contracts';
import { enrichBusinessAgentFixtures } from './business-agent-fixtures';
import { enrichResourceFixtures } from './resource-fixtures';
import { enrichRuntimeFixtures } from './runtime-fixtures';
import { enrichUserFixtures } from './user-fixtures';
import { enrichSharedFixtures } from './shared-fixtures';
import { enrichUserWorkspaceFixtures } from './user-workspace-fixtures';
import { enrichRuntimeTraceFixtures } from './runtime-trace-fixtures';
/** Synthetic Figma examples only; not production defaults or fixed platform semantics. */
const record = (module: Module, id: string, name: string, status: string, description: string, fields: Record<string, Scalar> = {}, links: string[] = []): RecordModel => ({ module, id, name, status, description, fields, links, revision: 1, updatedAt: '2026-09-21T08:00:00Z', source: 'mock' });
export function initialRecords(): RecordModel[] {
  const records: RecordModel[] = [
    record('users','u1','张三','enabled','产品经理',{phone:'13800005678',department:'产品部',principal_kind:'human'}),
    record('users','u2','李四','enabled','采购部门员工',{phone:'13900008821',department:'采购部',principal_kind:'human'}),
    record('users','u3','王五','enabled','财务部门员工',{phone:'13700003566',department:'财务部',principal_kind:'human'}),
    record('users','u4','赵六','disabled','技术部门员工',{phone:'13600009922',department:'技术部',principal_kind:'human'}),
    record('organizations','org1','示例企业','enabled','企业组织主数据',{code:'DEMO'}),
    record('units','unit1','示例企业','enabled','根组织单元',{organization_id:'org1',parent_id:'',code:'ROOT',sort_order:0}),
    record('units','unit2','产品部','enabled','产品与业务设计',{organization_id:'org1',parent_id:'unit1',code:'PRODUCT',sort_order:1}),
    record('units','unit3','采购部','enabled','示例业务部门',{organization_id:'org1',parent_id:'unit1',code:'PROCUREMENT',sort_order:2}),
    record('units','unit4','财务部','enabled','财务管理',{organization_id:'org1',parent_id:'unit1',code:'FINANCE',sort_order:3}),
    record('memberships','member1','张三 · 产品部','active','主归属',{platform_user_id:'u1',organization_unit_id:'unit2',membership_type:'employee',is_primary:true}),
    record('memberships','member2','李四 · 采购部','active','组织归属',{platform_user_id:'u2',organization_unit_id:'unit3',membership_type:'employee',is_primary:true}),
    record('providers','provider1','企业统一身份服务','enabled','身份联邦输入',{issuer:'https://identity.example.test/realms/demo'}),
    record('bindings','binding1','张三 · 企业 OIDC','active','外部身份绑定',{platform_user_id:'u1',identity_provider_id:'provider1',issuer:'https://identity.example.test/realms/demo',subject:'demo-zhangsan'}),
    record('platform-roles','pr1','业务设计人员','enabled','业务建模、规则与流程编排',{scope:'control-plane',members:'张三'}),
    record('platform-roles','pr2','Agent 管理员','enabled','Agent 装配、测试与版本管理',{scope:'control-plane',members:'张三'}),
    record('business-roles','br1','采购专员','enabled','业务办理与供应商协作',{scope:'business',members:'李四'}),
    record('business-roles','br2','部门经理','enabled','授权范围内的业务审批',{scope:'business',members:'张三'}),
    record('audit','audit1','身份绑定已创建','success','Platform User 与外部身份建立映射',{actor:'张三',target:'u1',event:'identity.bound',trace_id:'trace-demo-001'}),
    record('businesses','biz1','采购业务','Ready','规范采购申请、审批、执行及对账全流程',{dashboard_icon:'cart',version:'1.0.0',owner:'张三',readiness:'Ready',role_ref:'br1',role_state:'Confirmed',capability_state:'Confirmed',knowledge_state:'Confirmed',workflow:'提交申请 → 部门审批 → 企业能力执行 → 结果回传',rules:'金额与审批条件由业务版本维护',sla:'按业务节点配置'},['cap3','knowledge1']),
    record('businesses','biz2','报修业务','Missing Dependency','支持报修受理、派单、处理与反馈闭环',{dashboard_icon:'wrench',version:'0.8.0',owner:'张三',readiness:'Missing Dependency',workflow:'报修申请 → 受理 → 处理 → 确认',rules:'等待业务负责人确认',sla:'Needs Confirmation'},['cap2']),
    record('businesses','biz3','合同审批业务','Needs Confirmation','合同起草、审批、签署与归档流程',{dashboard_icon:'doc-purple',version:'0.9.0',owner:'张三',readiness:'Needs Confirmation'},[]),
    record('agents','agent1','企业服务 Agent','Published','为员工提供统一的业务咨询和办理入口',{version:'1.0.0',model:'model1',strategy:'先澄清，再调用已发布业务能力',channel:'Web / H5'},['cap1','knowledge1']),
    record('agents','agent2','业务协作助手','Draft','组合多业务能力，协助部门完成工作',{version:'0.2.0',model:'model1',strategy:'有歧义时请求用户确认'},[]),
    record('knowledge','knowledge1','采购制度知识库','Published','采购政策、供应商准入与操作说明',{version:'1.2.0',documents:12,model:'model2',access:'采购业务授权范围',index:'Ready'}),
    record('knowledge','knowledge2','设备维护知识库','Draft','设备检修流程与常见故障处理',{version:'0.3.0',documents:8,model:'model2',access:'业务授权范围',index:'Needs Confirmation'}),
    record('requirements','requirement1','供应商准入材料','Confirmed','关联已发布知识库版本',{version:'1.2.0',business:'biz1',knowledge:'knowledge1'}),
    record('requirements','requirement2','设备检修规程','Missing Dependency','需要补充适用设备与检修说明',{business:'biz2',knowledge:''}),
    record('data-sources','ds1','企业 ERP API','enabled','受控连接企业系统公开 API',{type:'REST API',endpoint:'https://erp.example.test/api',credential_ref:'credential://demo/erp',environment:'TEST'}),
    record('data-sources','ds2','企业数据目录','enabled','数据库能力发现与字段确认',{type:'PostgreSQL',endpoint:'catalog.example.test',credential_ref:'credential://demo/catalog',environment:'TEST'}),
    record('capabilities','cap1','提交采购申请','Published','版本化 Business Capability · Action',{scope:'business',kind:'Action',version:'1.0.0',business:'biz1',provider:'ds1',input:'subject, amount, attachments',output:'instance_id, status',idempotency:'required'}),
    record('capabilities','cap2','查询设备状态','Draft','Enterprise Capability · Query',{scope:'enterprise',kind:'Query',version:'0.1.0',business:'biz2',provider:'ds2',input:'asset_id',output:'status, location',idempotency:'not applicable'}),
    record('capabilities','cap3','企业申请接口','Published','Enterprise Capability · Action',{scope:'enterprise',kind:'Action',version:'1.0.0',provider:'ds1',input:'subject, amount',output:'external_reference',idempotency:'required'}),
    record('events','event1','企业系统结果回调','enabled','按事件契约关联业务实例',{source:'ds1',event_type:'business.completed',correlation:'instance_id',signature_ref:'credential://demo/events'}),
    record('plugins','plugin1','企业能力适配器','enabled','Generic Plugin · 公共契约适配',{version:'1.0.0',type:'Capability Provider',contract:'platform.capability.v1',credential_ref:'credential://demo/adapter'}),
    record('assets','asset1','企业服务资产集合','Published','业务、知识与能力的版本谱系',{version:'1.0.0',owner:'张三',lineage:'Business Version → Capability Version → Agent Version'},['biz1','cap1','agent1']),
    record('tests','test1','正常办理路径','通过','验证正常输入和业务确认流程',{agent:'agent1',input:'查询申请办理进度',expected:'返回结构化业务状态',actual:'返回结构化业务状态',suite:'regression'}),
    record('tests','test2','缺失必填信息','待运行','缺失字段应请求补充，不能执行 Action',{agent:'agent1',input:'提交申请',expected:'请求补充必填字段',actual:'',suite:'regression'}),
    record('tests','test3','无权限动作','待运行','未授权操作必须拒绝',{agent:'agent1',input:'执行未授权操作',expected:'拒绝执行',actual:'',suite:'regression'}),
    record('deployments','deploy1','企业服务 · TEST','运行中','已验证的不可变 Agent Version',{agent:'agent1',version:'1.0.0',environment:'TEST',previous_version:'0.9.0',snapshot:'snapshot-demo-100'}),
    record('deployments','deploy2','企业服务 · PROD','运行中','来自同一测试版本的受控部署',{agent:'agent1',version:'1.0.0',environment:'PROD',previous_version:'0.9.0',snapshot:'snapshot-demo-100'}),
    record('channels','channel1','Web 用户门户','enabled','绑定已部署 Agent',{type:'Web',deployment:'deploy2',credential_ref:'credential://demo/web'}),
    record('channels','channel2','企业微信','disabled','原生交互或安全降级至认证 H5',{type:'WeCom',deployment:'deploy2',credential_ref:'credential://demo/wecom'}),
    record('channels','channel3','飞书','disabled','企业渠道映射',{type:'Feishu',deployment:'deploy2',credential_ref:'credential://demo/feishu'}),
    record('instances','instance1','办公设备申请','等待审批','业务实例事实',{business:'biz1',agent:'agent1',version:'1.0.0',applicant:'u1',amount:2400,reference:'DEMO-2026-001'}),
    record('work','work1','审批办公设备申请','待处理','请核对申请信息与业务规则',{instance:'instance1',agent:'agent1',assignee:'u1',task_type:'approval',due:'2026-09-23'}),
    record('traces','trace1','能力执行链','success','平台边界内的结构化执行记录',{instance:'instance1',trace_id:'trace-demo-001',steps:'身份解析 → 权限复核 → Capability Router → Adapter',duration:'240ms'}),
    record('models','model1','企业对话模型','enabled','已注册的推理模型',{model_id:'demo-chat',type:'Chat',endpoint:'https://models.example.test/v1',credential_ref:'credential://demo/chat',context:32000}),
    record('models','model2','企业向量模型','enabled','知识索引使用的向量模型',{model_id:'demo-embedding',type:'Embedding',endpoint:'https://models.example.test/v1',credential_ref:'credential://demo/embedding',context:8000}),
    record('policies','policy1','平台默认模型策略','enabled','允许已验证模型参与业务执行',{chat:'model1',embedding:'model2',budget:1000,timeout:30,scope:'platform'}),
    record('policies','governance1','平台治理策略预览','enabled','Policy 与 Entitlement 的版本化预览配置',{scope:'governance',data_egress:'继承平台策略',anonymous_access:'禁止',high_impact_change:'需人工复核',channel_fallback:'认证 H5',retention:'继承平台策略',license_enforcement:'严格校验',published_agent_limit:3,runtime_concurrency:1,daily_budget:10000,queue_timeout:120,workload_priority:'低',quota_exhaustion:'排队并提示'}),
  ];
  return enrichRuntimeTraceFixtures(enrichSharedFixtures(enrichUserWorkspaceFixtures(enrichUserFixtures(enrichRuntimeFixtures(enrichResourceFixtures(enrichBusinessAgentFixtures(records)))))));
}
