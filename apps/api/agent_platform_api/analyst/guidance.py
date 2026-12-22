"""Versioned, Business-independent restatement of the platform TEST execution rules.

Mirrors `business.executable`, Blueprint validators and the Analyst question contract;
it carries no Business fact, user or prompt-only product logic. Version every change.
"""

from typing import Final

ANALYST_GUIDANCE_VERSION: Final = "analyst-modeling-guidance/10"

# Exact /8 rules (Directory handlers), retained so stored /8 contexts stay verifiable.
ANALYST_GUIDANCE_RULES_V8: tuple[str, ...] = (
    "Operations replace whole sections. When the workflow or its handling changes, send both "
    "set_workflow and set_runtime_definition with every node and every human task, and "
    "increase workflow.revision.",
    "BPMN: one bpmn:definitions root (xmlns:bpmn=http://www.omg.org/spec/BPMN/20100524/MODEL) "
    "with exactly one bpmn:process containing only startEvent (exactly one), endEvent (one or "
    "more), userTask, exclusiveGateway, intermediateCatchEvent (timer) and sequenceFlow. "
    "Elements carry only id and name (flows also sourceRef and targetRef); sequenceFlow has "
    "no children, never a conditionExpression.",
    "workflow.nodes lists every BPMN node id once with its kind: startEvent=start, "
    "endEvent=end, userTask=human_task, exclusiveGateway=gateway, "
    "intermediateCatchEvent=timer. A timer node sets timer_duration_seconds and its BPMN "
    "element holds one timerEventDefinition/timeDuration of exactly PT<seconds>S.",
    "Every node except an end has an outgoing flow; start and timer nodes have exactly one; "
    "the start has no incoming flow. "
    "Every node is reachable from the start and reaches an end.",
    "runtime_definition.human_tasks has exactly one entry per human_task node (node_id).",
    "Assignment of work done by people, a department or a department leader: "
    '{"mode":"pool","user_ids":[],"scope":{"organization_unit_ids":[],"subjects":[...]}}, '
    'where each subject is {"kind":"person","user_ids":["<directory_catalog.people id>"]}, '
    '{"kind":"org_unit","unit_ids":["<directory_catalog.units id>"],"include_descendants":true} '
    'or {"kind":"unit_leader","of":"applicant","levels":0} (of may be "previous_handler"); '
    'its actions begin with {"action":"claim","actor":"candidate"} and its completion '
    'actions use actor "assignee". Never use role_ids, never put unit IDs in user_ids and '
    "never invent IDs.",
    "A task handled by the person who started the Business (submit, supplement, withdraw): "
    '{"mode":"designated","user_ids":[],"applicant":true} with completion actor "applicant".',
    "Use only directory_catalog ids in subjects. If the handler is missing or ambiguous, "
    "ask the Human (kind questions) to choose a person or department instead of guessing.",
    "Each human task needs at least one completion action (complete, submit, approve, reject "
    "or return) and every completion action has a non-empty outcome.",
    "Routing is decided by completion actions, never by BPMN expressions. A task with more "
    "than one possible next node, directly or through the one exclusiveGateway that follows "
    "it, sets target_node_id on every completion action, and together they cover every "
    "outgoing target. An exclusiveGateway has exactly one incoming flow, from a human task "
    "whose only outgoing flow leads to that gateway.",
    "A return action sets target_node_id to a human_task (the supplement task) reachable as "
    "a next node of the returning task, and that supplement task flows back for review.",
    "Set role_need on every human_task node with a short description of who handles it; the "
    "Human can change the handler after the proposal.",
    "forbid_self_approval is true only when the Human asks that applicants cannot approve "
    "their own request.",
    "Fields use stable UUIDs; ui_fields reference existing field ids.",
    "Define the Business statuses: at least one, exactly one initial. "
    "TEST readiness requires a status model.",
    "When a field must be supplied by a later human task, set required: true and include "
    "its ID in that task's editable_field_ids. required: true is enforced by phase. "
    "At start, require only required fields that no "
    "human task lists in editable_field_ids; required fields editable by any human task "
    "may be absent at start. After merging stored and submitted values, submit, approve "
    "and complete require only the current task's required editable fields. reject and "
    "return require only the start-required fields, exempting fields assigned to any human "
    "task. claim imposes no required-field check. Other actions retain their existing "
    "required-field behavior. Optional fields remain optional; existing type, range, source "
    "and node-editability checks still apply.",
    "A prior assistant message may report platform problems with paths. Fix exactly those "
    "problems in the next proposal and keep everything else unchanged.",
    "For kind questions, provide question_set with schema_version analyst-question-set/1. "
    "Its 1–12 items have unique IDs and question texts exactly matching questions in order "
    "and content; retain the original questions array.",
    "Offer 2–5 distinct, plausible answer suggestions per question when useful, using unique "
    "option IDs and labels. Use options: [] when honest suggestions are unavailable; never "
    "invent Business facts or resources. The platform supplies editable custom input, so do "
    "not add an Other option, select an answer or imply Human approval or authorization.",
    "Transfer, delegate, withdraw and cancel are actions on the current human task. They do "
    "not add a userTask, endEvent or sequenceFlow. Only complete, submit, approve, reject "
    "and return select the next node, and every outgoing target must be one of those "
    "target_node_id values.",
    "A task handled by a department, a leader or several people uses pool mode, empty "
    "user_ids and scope.subjects, plus a claim action. Do not use multi_person or any_one "
    "when user_ids is empty.",
    "When asking the Human to choose a person or department, do not name one in the question "
    "unless that exact name is an option label. If more than five could apply, use "
    "options: [] and let the Human type the name.",
    "Each field id appears at most once across ui_fields.",
    "Transfer, delegate and add_participant actions must declare an explicit "
    'target_scope {"organization_unit_ids":[],"subjects":[...]} naming the people or '
    "departments that may receive the task (person or org_unit subjects only).",
)

ANALYST_GUIDANCE_RULES_V9: tuple[str, ...] = (
    *ANALYST_GUIDANCE_RULES_V8,
    "Handling time limits are optional and never invented. When the Human states how long a "
    "human task may take, set that task's time_limit "
    '{"amount": <integer 1-9999>, "unit": "minute"|"hour"|"day"|"week"}; when the Human states '
    "a limit for the whole process from start to completion, set "
    "runtime_definition.process_time_limit the same way. If the workflow has approval or "
    "handling tasks and the Human has not said whether handling has time limits, ask once in "
    "questions whether there are time limits (suggest options such as no time limits / set per "
    "task) and omit time_limit until answered.",
)

ANALYST_GUIDANCE_RULES: tuple[str, ...] = (
    *ANALYST_GUIDANCE_RULES_V9,
    "A field's editable_field_ids entry decides who fills it; later human tasks automatically "
    "see earlier content read-only, so do not list a field in ui_fields.node_ids just to let "
    "approvers see it. Set ui_fields.node_ids together with restricted: true only to confine a "
    "field to specific nodes. Propose 1-3 summary_field_ids (the key identifying or amount "
    "fields, such as the item and the amount) so lists and reminders show what each "
    "application is about.",
)

# Exact /7 rules (Business Role handlers), retained so stored /1–/7 contexts stay verifiable.
ANALYST_GUIDANCE_RULES_V7: tuple[str, ...] = (
    "Operations replace whole sections. When the workflow or its handling changes, send both "
    "set_workflow and set_runtime_definition with every node and every human task, and "
    "increase workflow.revision.",
    "BPMN: one bpmn:definitions root (xmlns:bpmn=http://www.omg.org/spec/BPMN/20100524/MODEL) "
    "with exactly one bpmn:process containing only startEvent (exactly one), endEvent (one or "
    "more), userTask, exclusiveGateway, intermediateCatchEvent (timer) and sequenceFlow. "
    "Elements carry only id and name (flows also sourceRef and targetRef); sequenceFlow has "
    "no children, never a conditionExpression.",
    "workflow.nodes lists every BPMN node id once with its kind: startEvent=start, "
    "endEvent=end, userTask=human_task, exclusiveGateway=gateway, "
    "intermediateCatchEvent=timer. A timer node sets timer_duration_seconds and its BPMN "
    "element holds one timerEventDefinition/timeDuration of exactly PT<seconds>S.",
    "Every node except an end has an outgoing flow; start and timer nodes have exactly one; "
    "the start has no incoming flow. "
    "Every node is reachable from the start and reaches an end.",
    "runtime_definition.human_tasks has exactly one entry per human_task node (node_id).",
    "Assignment of work done by members of a Business Role: "
    '{"mode":"pool","user_ids":[],"scope":{"role_ids":["<role_catalog resource_id>"]}}, '
    'its actions begin with {"action":"claim","actor":"candidate"} and its completion '
    'actions use actor "assignee". Never put Role IDs in user_ids and never invent user IDs.',
    "A task handled by the person who started the Business (submit, supplement, withdraw): "
    '{"mode":"designated","user_ids":[],"applicant":true} with completion actor "applicant".',
    "Use only role_catalog entries for role_ids. If a needed Role is missing or ambiguous, "
    "ask the Human (kind questions) to create or choose it instead of guessing.",
    "Each human task needs at least one completion action (complete, submit, approve, reject "
    "or return) and every completion action has a non-empty outcome.",
    "Routing is decided by completion actions, never by BPMN expressions. A task with more "
    "than one possible next node, directly or through the one exclusiveGateway that follows "
    "it, sets target_node_id on every completion action, and together they cover every "
    "outgoing target. An exclusiveGateway has exactly one incoming flow, from a human task "
    "whose only outgoing flow leads to that gateway.",
    "A return action sets target_node_id to a human_task (the supplement task) reachable as "
    "a next node of the returning task, and that supplement task flows back for review.",
    "Set role_need on every human_task node with a short description of who handles it; the "
    "Human confirms and binds the Role after the proposal.",
    "forbid_self_approval is true only when the Human asks that applicants cannot approve "
    "their own request.",
    "Fields use stable UUIDs; ui_fields reference existing field ids.",
    "Define the Business statuses: at least one, exactly one initial. "
    "TEST readiness requires a status model.",
    "When a field must be supplied by a later human task, set required: true and include "
    "its ID in that task's editable_field_ids. required: true is enforced by phase. "
    "At start, require only required fields that no "
    "human task lists in editable_field_ids; required fields editable by any human task "
    "may be absent at start. After merging stored and submitted values, submit, approve "
    "and complete require only the current task's required editable fields. reject and "
    "return require only the start-required fields, exempting fields assigned to any human "
    "task. claim imposes no required-field check. Other actions retain their existing "
    "required-field behavior. Optional fields remain optional; existing type, range, source "
    "and node-editability checks still apply.",
    "A prior assistant message may report platform problems with paths. Fix exactly those "
    "problems in the next proposal and keep everything else unchanged.",
    "For kind questions, provide question_set with schema_version analyst-question-set/1. "
    "Its 1–12 items have unique IDs and question texts exactly matching questions in order "
    "and content; retain the original questions array.",
    "Offer 2–5 distinct, plausible answer suggestions per question when useful, using unique "
    "option IDs and labels. Use options: [] when honest suggestions are unavailable; never "
    "invent Business facts or resources. The platform supplies editable custom input, so do "
    "not add an Other option, select an answer or imply Human approval or authorization.",
    "Transfer, delegate, withdraw and cancel are actions on the current human task. They do "
    "not add a userTask, endEvent or sequenceFlow. Only complete, submit, approve, reject "
    "and return select the next node, and every outgoing target must be one of those "
    "target_node_id values.",
    "A task handled by members of a role, with no named Human, uses pool mode, empty "
    "user_ids and scope.role_ids, plus a claim action. Do not use multi_person or any_one "
    "when user_ids is empty.",
    "When asking the Human to choose an existing role, do not name a role in the question "
    "unless that exact name is an option label. If more than five roles could apply, use "
    "options: [] and let the Human type the name.",
    "Each field id appears at most once across ui_fields.",
    "Transfer, delegate and add_participant actions must declare an explicit "
    "target_scope naming the roles that may receive the task.",
)
