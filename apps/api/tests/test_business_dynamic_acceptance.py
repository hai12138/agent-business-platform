"""Post-Core A/B/C acceptance at secured HTTP and repository seams.

C was selected after Core checkpoint 1bdf8e8: community seed exchange.
Only fixtures are added here; no domain table, template or React page is added.
External capability/knowledge/policy registries are explicitly synthetic, never production.
"""

from collections.abc import Mapping
from uuid import UUID, uuid4

import pytest
from test_access_http import SecuredHttp, access_request, bearer
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database

from agent_platform_api.authorization.catalog import MODELING_ACTIONS
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.business.domain import Blueprint, ResourceKind
from agent_platform_api.business.resources import RegistryResource, StaticResourceCatalog
from agent_platform_api.business.service import ModelingService
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.business_resources import PostgresModelingResourceCatalog
from agent_platform_api.persistence.role_repository import PostgresBusinessRoleRepository
from agent_platform_api.role.service import BusinessRoleService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


class AcceptanceCatalog:
    """Real platform role catalog plus labelled external registry contract fixtures."""

    def __init__(self, dsn: str, resources: tuple[RegistryResource, ...]) -> None:
        self.platform = PostgresModelingResourceCatalog(dsn)
        self.external = StaticResourceCatalog(resources)

    def search(self, kind: ResourceKind, query: str) -> tuple[RegistryResource, ...]:
        return (self.platform if kind == ResourceKind.ROLE else self.external).search(kind, query)

    def get(self, kind: ResourceKind, resource_id: UUID) -> RegistryResource | None:
        return (self.platform if kind == ResourceKind.ROLE else self.external).get(
            kind, resource_id
        )


@pytest.mark.parametrize(
    "name,field_label,review,knowledge,capability,terminal",
    [
        ("采购", "申请金额", "审核申请", "采购制度", "查询供应商资质", "采购确认"),
        ("工单", "影响设备数量", "分派工单", "设备维修规程", "查询设备档案", "工单关闭"),
        (
            "社区种子交换登记",
            "可交换种子包数",
            "核验交换登记",
            "种子交换安全指南",
            "查询种子批次",
            "交换确认",
        ),
    ],
)
def test_dynamic_business_from_interview_to_frozen_version(
    secured: SecuredHttp,
    modeling_database: str,
    name: str,
    field_label: str,
    review: str,
    knowledge: str,
    capability: str,
    terminal: str,
) -> None:
    author = secured.roles.create_role(code="dynamic-author", name="Dynamic author")
    secured.roles.assign_user(author.id, secured.reader_id)
    secured.store.replace_role_policies(
        PermissionDomain.PLATFORM,
        author.id,
        tuple(
            PermissionPolicy(
                uuid4(),
                author.id,
                PermissionDomain.PLATFORM,
                action.action,
                action.resource_type,
                DecisionEffect.ALLOW,
            )
            for action in MODELING_ACTIONS
        ),
        expected_version=secured.store.policy_state()[0],
        actor_id=secured.admin_id,
    )
    global_role = BusinessRoleService(
        PostgresBusinessRoleRepository(modeling_database)
    ).create_role(
        code="existing-reviewer",
        name=review + "负责人",
    )
    knowledge_id, capability_id, policy_id = uuid4(), uuid4(), uuid4()
    catalog = AcceptanceCatalog(
        modeling_database,
        (
            RegistryResource(
                id=knowledge_id,
                kind=ResourceKind.KNOWLEDGE,
                name=knowledge,
                version="2",
                published=True,
                validity_verified=True,
                access_verified=True,
                coverage=(knowledge,),
            ),
            RegistryResource(
                id=capability_id,
                kind=ResourceKind.CAPABILITY,
                name=capability,
                version="3",
                published=True,
                validity_verified=True,
                access_verified=True,
            ),
            RegistryResource(
                id=policy_id, kind=ResourceKind.POLICY, name="Fixture authorization", version="1"
            ),
        ),
    )
    service = ModelingService(PostgresBusinessRepository(modeling_database), catalog=catalog)
    secured.app.state.modeling_service = service

    def request(
        method: str, path: str, payload: Mapping[str, object] | None = None, expected: int = 200
    ) -> dict[str, object]:
        status, body = access_request(secured.app, method, path, payload, bearer("reader-token"))
        assert status == expected, body
        assert isinstance(body, dict)
        return body

    created = request(
        "POST",
        "/v1/businesses",
        {
            "blueprint": {
                "metadata": {
                    "name": name,
                    "purpose": review + "，依据" + knowledge + "，完成" + terminal,
                }
            }
        },
        201,
    )
    business_id = UUID(str(created["id"]))
    base = "/v1/businesses/" + str(business_id)
    field_id, rule_id, initial_id, terminal_id = uuid4(), uuid4(), uuid4(), uuid4()
    xml = (
        '<definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL">'
        '<process id="flow"><startEvent id="start"/><userTask id="review"/>'
        '<serviceTask id="lookup"/><endEvent id="end"/>'
        '<sequenceFlow id="a" sourceRef="start" targetRef="review"/>'
        '<sequenceFlow id="b" sourceRef="review" targetRef="lookup"/>'
        '<sequenceFlow id="c" sourceRef="lookup" targetRef="end"/></process></definitions>'
    )
    definition = {
        "workflow": {
            "id": str(uuid4()),
            "revision": 1,
            "bpmn_xml": xml,
            "nodes": [
                {"id": "start", "name": "开始", "kind": "start"},
                {
                    "id": "review",
                    "name": review,
                    "kind": "human_task",
                    "role_need": review + "负责人",
                    "knowledge_needs": [knowledge],
                    "precondition_rule_id": str(rule_id),
                },
                {
                    "id": "lookup",
                    "name": capability,
                    "kind": "capability",
                    "capability_need": capability,
                },
                {"id": "end", "name": "结束", "kind": "end"},
            ],
        },
        "fields": [
            {
                "id": str(field_id),
                "name": field_label,
                "code": "requested_quantity",
                "field_type": "decimal",
                "required": True,
                "validation": {"minimum": 1},
                "classification": "Internal",
                "source": {"kind": "PlatformOwned"},
            }
        ],
        "ui_fields": [{"field_id": str(field_id), "label": field_label, "node_ids": ["review"]}],
        "rules": [
            {
                "id": str(rule_id),
                "name": "提交条件",
                "group": "entry",
                "conditions": [{"field_id": str(field_id), "operator": "gte", "value": 1}],
                "decision": "ready_for_review",
            }
        ],
        "statuses": [
            {"id": str(initial_id), "code": "requested", "label": "待核验", "initial": True},
            {"id": str(terminal_id), "code": "completed", "label": terminal, "terminal": True},
        ],
        "transitions": [
            {
                "from_id": str(initial_id),
                "to_id": str(terminal_id),
                "workflow_node_id": "end",
                "rule_id": str(rule_id),
            }
        ],
    }
    proposed = request(
        "POST",
        base + "/proposals",
        {
            "expected_revision": 1,
            "interview": {
                "statement": "请确认结构化业务定义：" + name,
                "operations": [
                    {"kind": "set_workflow", "value": definition["workflow"]},
                    {
                        "kind": "set_data_schema",
                        "fields": definition["fields"],
                        "ui_fields": definition["ui_fields"],
                    },
                    {"kind": "set_rules", "value": definition["rules"]},
                    {
                        "kind": "set_status_model",
                        "statuses": definition["statuses"],
                        "transitions": definition["transitions"],
                    },
                    {
                        "kind": "set_configuration",
                        "value": {"triggers": [{"kind": "manual", "name": "登记"}]},
                    },
                ],
            },
        },
        201,
    )
    assert service.get(business_id).revision == 1
    assert not service.get(business_id).blueprint.requirements
    request(
        "POST", base + "/proposals/" + str(proposed["id"]) + "/confirm", {"expected_revision": 1}
    )
    confirmed = service.get(business_id)
    assert confirmed.draft_id == UUID(str(created["draft_id"]))
    assert {r.kind for r in confirmed.blueprint.requirements} == {
        ResourceKind.ROLE,
        ResourceKind.KNOWLEDGE,
        ResourceKind.CAPABILITY,
    }
    request("POST", base + "/versions", {"expected_revision": 2}, 422)
    for need in confirmed.blueprint.requirements:
        resolution = request("GET", base + "/resources/" + need.kind.value)
        assert resolution["state"] == "candidate"
        target = {
            ResourceKind.ROLE: global_role.id,
            ResourceKind.KNOWLEDGE: knowledge_id,
            ResourceKind.CAPABILITY: capability_id,
        }[need.kind]
        existing = catalog.get(need.kind, target)
        assert existing is not None
        request(
            "POST",
            base + "/bindings",
            {
                "expected_revision": service.get(business_id).revision,
                "requirement_id": str(need.id),
                "resource_id": str(target),
                "version": existing.version,
            },
        )
    declared = service.get(business_id).blueprint.model_dump(mode="json")
    declared["capabilities"] = [
        {
            "id": str(uuid4()),
            "version": "1",
            "name": "查询" + name + "状态",
            "kind": "Query",
            "input_fields": [str(field_id)],
            "output_fields": [str(field_id)],
            "semantics": "读取已授权的业务记录状态",
            "side_effects": "None",
            "intent": "sync",
            "authorization": {"resource_id": str(policy_id), "version": "1"},
            "capability_requirement_ids": [],
        }
    ]
    request("PUT", base + "/draft", {"expected_revision": 5, "blueprint": declared})
    ready = request("GET", base + "/readiness")
    assert ready["design_ready"] is True and ready["test_ready"] is True
    assert ready["production_ready"] is False and ready["evidence_origin"] == "synthetic"
    frozen = request("POST", base + "/versions", {"expected_revision": 6}, 201)
    assert frozen["status"] == "Frozen"
    assert len(str(frozen["integrity_hash"])) == 64
    snapshot = Blueprint.model_validate(frozen["blueprint"])
    assert snapshot.metadata.name == name
    assert snapshot.fields[0].name == field_label
    assert snapshot.ui_fields[0].field_id == field_id
    assert snapshot.rules[0].decision == "ready_for_review"
    assert snapshot.statuses[1].label == terminal
    assert len(snapshot.bindings) == 3
    assert snapshot.capabilities[0].kind == "Query"
    assert snapshot.workflow is not None and snapshot.workflow.bpmn_xml == xml
    version_id = UUID(str(frozen["id"]))
    assert service.impact(ResourceKind.ROLE, global_role.id)[-1].version_ids == (version_id,)
    changed = snapshot.model_dump(mode="json")
    changed["metadata"]["purpose"] = "后续修改不影响已有冻结版本"
    request("PUT", base + "/draft", {"expected_revision": 6, "blueprint": changed})
    assert request("GET", base + "/versions/" + str(version_id)) == frozen
    assert len(service.history(business_id)) == 7
    assert [e.operation for e in service.events(business_id)].count("version.frozen") == 1
    assert service.get(business_id).draft_id == confirmed.draft_id
