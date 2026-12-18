"""Read exact platform facts; no provider requests or release qualification from client flags."""

import logging
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from agent_platform_api.agent.assembly import AgentAssemblyService
from agent_platform_api.agent.errors import AgentError, PublicationError
from agent_platform_api.agent.routing_carry import routing_run
from agent_platform_api.agent.routing_evaluation_domain import routing_gate
from agent_platform_api.agent.runtime_composition import AgentRuntimeServices
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.version import snapshot_hash

from .domain import (
    Candidate,
    Channel,
    Check,
    ReleaseError,
    Source,
    TestReleaseItem,
    TestReleasePage,
)

logger = logging.getLogger(__name__)


class PlatformReleaseSource:
    def __init__(self, assembly: AgentAssemblyService, runtime: AgentRuntimeServices) -> None:
        self.assembly, self.runtime = assembly, runtime

    def capture(self, configuration: UUID, subject: Subject, trace: UUID) -> Source:
        admin = self.runtime.availability.administration
        config = admin.read(configuration, subject=subject, trace_id=trace)
        version = self.assembly.version(
            config.agent_id, config.agent_version_id, subject=subject, trace_id=trace
        )
        state = self.runtime.availability.read(config.id, subject=subject, trace_id=trace)
        if state is None or not state.enabled:
            raise ReleaseError("release_source_not_enabled")
        self.runtime.availability.require(config)
        return Source(version=version, configuration=config, availability=state)

    def require_agent(self, agent: UUID, subject: Subject, trace: UUID) -> None:
        self.assembly.get(agent, subject=subject, trace_id=trace)

    def inspect(self, candidate: Candidate, subject: Subject, trace: UUID) -> tuple[Check, ...]:
        source = candidate.source
        checks = [
            Check(code="immutable_content", passed=source.content_hash == candidate.content_hash)
        ]
        availability = self.runtime.availability
        try:
            config = availability.administration.repository.get(source.configuration.id)
            state = availability.repository.find(config.id)
            matches = config == source.configuration and state == source.availability
            if not matches:
                logger.warning(
                    "test availability differs from the release snapshot: configuration=%s state=%s",
                    config == source.configuration, state == source.availability,
                )  # fmt: skip
            if matches:
                availability.require(config)
            checks.append(
                Check(
                    code="test_availability_current",
                    passed=matches,
                    source_id=config.id,
                    source_hash=source.availability.integrity_hash,
                )
            )
        except (AgentError, PublicationError, AccessDeniedError) as error:
            logger.warning("test availability check failed: %s %s", type(error).__name__, error)
            checks.append(Check(code="test_availability_current", passed=False))
        publications = availability.publications
        for reference in source.version.capabilities:
            try:
                mapping = publications.resolve_available(reference.publication_id)
                test = publications.repository.passing_test(mapping.id, mapping.digest)
                valid = bool(test and mapping.digest == reference.digest and test.state == "passed")
                checks.append(
                    Check(
                        code="capability_query_execution"
                        if mapping.declaration.kind == "Query"
                        else "capability_action_execution",
                        passed=valid,
                        source_id=reference.publication_id,
                        source_hash=reference.digest,
                    )
                )
            except (AgentError, PublicationError, AccessDeniedError):
                checks.append(
                    Check(
                        code="capability_execution",
                        passed=False,
                        source_id=reference.publication_id,
                    )
                )
        # Publish/resume/bind use the actual command Human; entry uses the entering Human.
        # Validate exact knowledge independently of the historical TEST deployer's authority.
        for knowledge_reference in source.version.configuration.extra_knowledge:
            valid = False
            try:
                if availability.knowledge is not None:
                    availability.knowledge.validate(
                        (knowledge_reference,), subject=subject, trace_id=trace
                    )
                    valid = True
            except (AgentError, AccessDeniedError):
                pass
            checks.append(
                Check(
                    code="knowledge_publication",
                    passed=valid,
                    source_id=knowledge_reference.resource_id,
                )
            )
        policy = source.version.configuration.model_policy
        model_valid = False
        try:
            model = availability.model_policies.resolve(
                policy, pool="agent_runtime", task="intent_classification", environment="TEST"
            )
            # No capabilities means no test claim to compare with (knowledge-only):
            # valid when the model policy still resolves.
            model_valid = (
                source.availability.model_evidence_hash is None
                and not (source.version.capabilities)
                or snapshot_hash(model.evidence.model_dump(mode="json"))
                == (source.availability.model_evidence_hash)
            )
        except AgentError:
            pass
        checks.append(
            Check(
                code="model_binding",
                passed=model_valid,
                source_id=(
                    shown.resource_id
                    if (shown := source.version.configuration.model or policy)
                    else None
                ),
                source_hash=source.availability.model_evidence_hash,
            )
        )
        checks.append(self._routing_check(source))
        # Existing entry, workload and dispatcher graph is TEST-only. Never relabel those grants.
        checks.append(Check(code="environment_runtime", passed=candidate.environment == "TEST"))
        return tuple(checks)

    def _routing_check(self, source: Source) -> Check:
        repository = self.runtime.routing_evaluations.repository
        version = source.version
        if not version.capabilities and not version.configuration.data_qa_models:
            # Nothing to route between: the capability-routing gate does not apply.
            return Check(code="routing_evaluation_passed", passed=True)
        with repository.transaction():
            found = routing_run(
                repository, version, lambda: self.assembly.repository.versions(version.agent_id)
            )
            if found is None:
                return Check(code="routing_evaluation_passed", passed=False)
            run = found.run
            gate = routing_gate(run, repository.results(run.id), repository.overrides(run.id))
        return Check(
            code="routing_evaluation_passed",
            passed=gate.passed,
            source_id=run.id,
            source_hash=run.integrity_hash,
            rate_percent=gate.rate_percent,
            observed_at=gate.observed_at,
            uncovered_publication_ids=gate.uncovered_publication_ids,
            has_negative=gate.has_negative,
            manual_passed=gate.manual_passed or None,
            carried_from_version_id=found.version.id if found.carried else None,
        )

    def verify_channel(self, channel: Channel) -> tuple[Check, ...]:
        kind = channel.configuration.settings.kind
        return (
            Check(code="environment_runtime", passed=channel.environment == "TEST"),
            Check(code="channel_adapter", passed=kind in ("web", "h5", "wechat")),
        )

    def test_page(self, subject: Subject, trace: UUID, limit: int, offset: int) -> TestReleasePage:
        admin = self.runtime.availability.administration
        with admin.repository.transaction():
            principal = admin.authority.directory.principal(subject)
            if (
                subject.kind != SubjectKind.HUMAN
                or not principal.enabled
                or not principal.facts_complete
            ):
                raise AccessDeniedError()
            visible: list[TestReleaseItem] = []
            scanned = 0
            finished = False
            while len(visible) < offset + limit + 1:
                if scanned >= 10000:
                    raise ReleaseError("release_directory_scan_limit")
                batch = admin.repository.list_configurations(100, scanned)
                scanned += len(batch)
                for config in batch:
                    try:
                        admin.read(config.id, subject=subject, trace_id=trace)
                        version = self.assembly.version(
                            config.agent_id,
                            config.agent_version_id,
                            subject=subject,
                            trace_id=trace,
                        )
                    except AccessDeniedError:
                        continue
                    availability = self.runtime.availability.repository.find(config.id)
                    state: Literal["enabled", "disabled", "stale", "unavailable"] = "unavailable"
                    if availability is not None:
                        if not availability.enabled:
                            state = "disabled"
                        elif (
                            availability.configuration_revision,
                            availability.configuration_digest,
                        ) != (config.revision, config.digest):
                            state = "stale"
                        else:
                            state = "enabled"
                    visible.append(
                        TestReleaseItem(
                            configuration=config,
                            version=version,
                            availability=availability,
                            state=state,
                        )
                    )
                if len(batch) < 100:
                    finished = True
                    break
            items = tuple(visible[offset : offset + limit])
            return TestReleasePage(
                items=items,
                next_offset=offset + limit
                if len(visible) > offset + limit or not finished
                else None,
                observed_at=datetime.now(UTC),
                enabled_count=sum(item.state == "enabled" for item in items),
                version_count=len(items),
            )
