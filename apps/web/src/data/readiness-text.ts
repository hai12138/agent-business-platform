/** Chinese display text for the fixed English detail strings emitted by the backend readiness facts. */

const FIXED: Record<string, string> = {
  'Connected, typed BPMN definition': '流程图完整连通，各步骤类型明确',
  'TEST execution rules satisfied': '满足测试环境的执行规则',
  'Stable dynamic fields': '已定义稳定的业务字段',
  'Independent Business Status': '已定义独立的业务状态',
  'Human task needs an existing global Business Role requirement': '人工步骤需要指定一个已有的业务角色',
  'Human task needs a Business Role requirement or an assignment subject': '人工步骤需要指定业务角色，或指定人员 / 部门',
  'Subject reference (current people and units apply at run time)': '人员 / 部门引用（以运行时的当前人员与部门为准）',
  'Capability node needs a confirmed Enterprise Capability requirement': '能力步骤需要已确认的企业能力',
  'Knowledge need must pass analysis and human confirmation': '资料需求需经分析并由人工确认',
  'Classified data requires an explicit egress policy reference': '包含敏感信息的字段必须指定外发规则',
  'File field cannot be required at start; collect it in a human task': '附件字段不能在发起时必填，请在人工步骤中收集',
  'No modeled resource requirement': '没有需要的外部资源',
  'Exact tested published contract and current real Service Identity': '能力契约已发布并通过测试，且服务身份有效',
  'Installed exact plugin profile qualified': '已安装的插件配置通过资格检查',
  'Required plugin mechanism or exact dependencies remain unqualified': '所需插件机制或依赖版本尚未通过资格检查',
  'Testing and production approval are outside S2': '测试与生产环境审批不在本阶段范围内',

  'explicit runtime graph required': '需要明确的流程执行图',
  'exactly one workflow process required': '流程图中必须有且仅有一个流程',
  'unsupported executable node': '流程中包含暂不支持执行的步骤类型',
  'unowned execution configuration': '流程图中包含未归属的执行配置',
  'arbitrary expressions prohibited': '流程图中不允许使用自定义表达式',
  'missing node or flow identity': '流程图中有步骤或连线缺少编号',
  'source execution expressions prohibited': '流程连线上不允许使用执行表达式',
  'semantic nodes must match executable graph': '业务步骤必须与流程图中的步骤一致',
  'dangling sequence flow': '流程图中有未连接到步骤的连线',
  'one start and at least one end required': '流程需要一个开始步骤和至少一个结束步骤',
  'start cannot have incoming flow': '开始步骤不能有进入的连线',
  'missing or invalid workflow path': '流程路径缺失或无效',
  'ambiguous workflow path': '流程路径不明确，存在多条出口',
  'unreachable or non-terminating workflow': '流程中有无法到达的步骤，或无法走到结束',
  'outcome gateway needs one immediate Human source': '按结果分支的判断需要紧接在一个人工步骤之后',
  'explicit outcome routing required': '需要明确按办理结果走向',
  'duplicate outgoing target': '同一步骤有重复的后续去向',
  'every completion requires a declared route': '每种办理结果都需要声明后续去向',
  'ambiguous outcome route': '办理结果的去向不明确',
  'unmapped outgoing route': '有后续去向没有对应的办理结果',
  'invalid BPMN connectivity reference': '流程图连线引用无效',
  'Timer must match explicit literal duration': '定时步骤的时长必须与声明一致',
  'exactly one Timer definition required': '定时步骤必须有且仅有一个定时设置',
  'plugin_runtime_qualification_required': '需要先通过插件运行资格检查',
  'explicit runtime definition required': '需要明确的运行定义',
  'capability node requires its exact confirmed binding': '能力步骤需要已确认的企业能力绑定',
  'external query requires its exact confirmed binding': '外部查询需要已确认的企业能力绑定',
  'external action requires its exact confirmed binding': '外部写入需要已确认的企业能力绑定',
  'capability execution is TEST only': '能力执行目前仅限测试环境',
  'explicit handling completion required': '人工步骤需要明确的办理完成方式',
  'pool requires explicit claim': '候选池办理需要明确的认领动作',
  'participant positive aggregation must be unambiguous': '多人办理的通过规则必须明确',
  'explicit target scope required': '转办、委派或加人需要明确的目标范围',
  'explicit participant placement and completion required': '加人办理需要明确的加入位置和完成方式',
  'explicit delegated result action required': '委派办理需要明确的结果动作',
  'declared return path required': '退回需要声明退回路径',
  'return requires a declared Human supplement node': '退回必须指向已声明的人工补充步骤',
  'action target must match declared workflow path': '动作目标必须与流程中声明的路径一致',
  ParseError: '流程图格式无法解析',
  DeploymentNotReady: '流程尚不满足测试执行规则',

  'nonempty_notification_v5_required': '需要至少一个通知配置',
  'v5_capability_execution_unqualified': '能力执行配置尚未通过资格检查',
  'calendar_sla_qualification_required': '服务时限与日历需要先通过资格检查',
  'event_or_schedule_start_unqualified': '事件或定时启动尚未通过资格检查',
  'legacy_plugin_execution_not_admitted': '不支持旧版插件执行配置',
  'plugin_mechanism_unqualified': '插件机制尚未通过资格检查',
  'notification_task_and_channel_required': '通知需要指定办理步骤和渠道',
  'notification_parameters_unqualified': '通知参数不符合要求',
  'notification_channel_required': '通知需要指定渠道',
  'exact_channel_version_required': '渠道需要指定确切版本',
  'notification_dependency_missing': '通知所依赖的资源缺失',
  'notification_dependency_disabled': '通知所依赖的资源已停用',
  'manifest_mechanism_mismatch': '插件清单与所选机制不一致',
  'manifest_parameter_mismatch': '插件清单与参数不一致',
  'manifest_parameter_profile_mismatch': '插件清单与参数配置不一致',
  'exact_current_service_required': '需要使用当前有效的服务身份',
  'manifest_dependency_unqualified': '插件清单的依赖尚未通过资格检查',
  'notification_recipient_unqualified': '通知接收人不符合要求',
  'nonempty_local_automation_v5_required': '需要至少一个自动化配置',
  'legacy_or_capability_automation_unqualified': '旧版或能力类自动化尚未通过资格检查',
  'duplicate_sla_node': '同一步骤重复设置了服务时限',
  'sla_declaration_binding_mismatch': '服务时限声明与绑定不一致',
  'sla_task_and_channel_required': '服务时限需要指定办理步骤和渠道',
  'sla_parameters_unqualified': '服务时限参数不符合要求',
  'sla_binding_required': '服务时限需要完成绑定',
  'sla_dependency_missing': '服务时限所依赖的资源缺失',
  'sla_dependency_disabled': '服务时限所依赖的资源已停用',
  'sla_manifest_profile_mismatch': '服务时限的插件清单与配置不一致',
  'published_working_calendar_required': '需要已发布的工作日历',
  'sla_calendar_or_parameters_invalid': '服务时限的日历或参数无效',
  'sla_manifest_dependency_mismatch': '服务时限的插件清单依赖不一致',
  'sla_deadline_required': '服务时限需要设置截止时间',
  'exact_dependency_version_required': '依赖需要指定确切版本',
  'trigger_declaration_binding_mismatch': '启动触发声明与绑定不一致',
  'trigger_binding_invalid': '启动触发绑定无效',
  'trigger_absolute_utc_date_required': '启动触发需要明确的日期时间',
  'trigger_exact_task_completed_source_required': '启动触发需要指定确切的来源步骤',
  'trigger_source_reference_invalid': '启动触发的来源引用无效',
  'trigger_runtime_v5_required': '启动触发需要使用新版运行配置',
  'legacy_or_unbound_trigger_automation': '旧版或未绑定的触发自动化',
  'trigger_manifest_invalid': '启动触发的插件清单无效',
  'trigger_dependency_unavailable': '启动触发所依赖的资源不可用',
  'trigger_source_version_missing': '启动触发缺少来源版本',
  'trigger_source_human_task_required': '启动触发的来源必须是人工步骤',
  'task-completed-local-notification.v1': '办理完成通知配置通过资格检查',
  'local-human-task-sla.v1': '人工步骤服务时限配置通过资格检查',
  'local-business-start-trigger.v1': '业务启动触发配置通过资格检查',
};

const KIND_LABELS: Record<string, string> = {
  business_role: '业务角色', data_source: '数据源', enterprise_capability: '企业能力', model: '模型',
  credential: '凭据', service_identity: '服务身份', knowledge_asset: '知识资产', plugin: '插件',
  channel: '渠道', business_permission_policy: '业务权限策略', data_egress_policy: '外发规则',
  workflow: '流程',
};

/** Every fixed string this module translates, for exhaustive tests. */
export const READINESS_DETAIL_STRINGS: readonly string[] = Object.keys(FIXED);
export const READINESS_DEPENDENCY_KINDS: readonly string[] = Object.keys(KIND_LABELS);

export const READINESS_DETAIL_FALLBACK = '检查项未通过（原因见业务设计器）';

const hasChinese = (value: string) => /[\u4e00-\u9fff]/.test(value);

export interface ReadinessDetail { text: string; title?: string }

/** Requirement descriptions pass through; known backend strings map to Chinese; the rest fall back. */
export function readinessDetail(key: string, detail: string): ReadinessDetail {
  if (key.startsWith('requirement/')) return { text: detail };
  if (Object.prototype.hasOwnProperty.call(FIXED, detail)) return { text: FIXED[detail] };
  const exact = detail.match(/^Exact (.+) version reference$/);
  if (exact) return { text: '已固定的' + (KIND_LABELS[exact[1]] ?? '资源') + '版本引用' };
  if (!detail) return { text: '' };
  if (hasChinese(detail)) return { text: detail };
  return { text: READINESS_DETAIL_FALLBACK, title: detail };
}

export const readinessDetailText = (key: string, detail: string): string => readinessDetail(key, detail).text;
