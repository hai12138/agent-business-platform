"""Current model UI decisions intersect the actual composite command boundaries.

The credential service remains the authority at execution. Parent Registry ownership
is never inferred from its child, creator, revision actor or the requesting Human.
"""

from dataclasses import replace

from .domain import ResourceFacts, Subject, SubjectKind


def restrict(resource: ResourceFacts, action: str, subject: Subject) -> ResourceFacts:
    kind = resource.resource_type
    if kind not in ("model_registry", "model_policy", "model_credential"):
        return resource
    valid = resource.facts_complete and subject.kind is SubjectKind.HUMAN
    owner = resource.owner if kind == "model_credential" else None
    if kind == "model_registry" and action == "enable":
        facts = resource.model_advisory
        valid = valid and resource.id is not None and resource.environment == "TEST"
        valid = valid and facts is not None and facts.registry_disabled
    credential = kind == "model_credential" or action == "test_connection"
    if credential:
        facts = resource.model_advisory
        valid = valid and resource.id is not None and resource.environment == "TEST"
        valid = valid and facts is not None and facts.credential_exists is not None
        if facts is not None:
            if facts.credential_exists:
                valid = valid and facts.credential_owner == subject
            else:
                valid = valid and kind == "model_credential" and action in ("read", "provision")
            # test_connection is the permission intersection for saved results too.
            # Only the command/target guard admits a new test on an enabled Registry.
            if facts.registry_disabled and action not in ("read", "revoke", "test_connection"):
                valid = False
    return replace(resource, owner=owner, facts_complete=valid)


def intersections(resource: ResourceFacts, action: str) -> tuple[tuple[str, ResourceFacts], ...]:
    """First provision checks explicit use permission with owner=None, never fake ownership.

    Generic use of an absent child is denied by restrict(). This one internal prospective
    permission check neither resolves a secret nor claims that a persisted child exists.
    """
    if resource.resource_type not in ("model_credential", "model_registry"):
        return ()
    if resource.resource_type == "model_registry" and action == "enable":
        return (("read", replace(resource, owner=None)),)
    if resource.resource_type == "model_registry" and action != "test_connection":
        return ()
    facts = resource.model_advisory
    if facts is None or not resource.facts_complete:
        return ()
    parent = replace(resource, resource_type="model_registry", owner=None)
    child = replace(resource, resource_type="model_credential", owner=facts.credential_owner)
    checks: list[tuple[str, ResourceFacts]] = [("read", parent)]
    if action != "read":
        checks.append(("read", child))
    if action in ("provision", "revoke"):
        checks.append(("update", parent))
    if action in ("provision", "test_connection"):
        checks.append(("use", child))
    return tuple(checks)
