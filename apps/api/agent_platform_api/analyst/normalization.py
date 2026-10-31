"""Shape-only rewrites of an Analyst JSON response before validation.

Each rule restates a fixed platform constraint (claim before handling a pool task, a
completion names its outcome, an applicant handles their own task) and never adds a
Role, user, field, route or Business fact. Idempotent; unknown shapes pass through.
"""

import copy
from typing import Any

_COMPLETION = ("complete", "submit", "approve", "reject", "return")
_ACTION_LIMIT = 12


def normalize_response_payload(payload: Any) -> Any:
    if not isinstance(payload, dict) or payload.get("kind") != "interview":
        return payload
    result = copy.deepcopy(payload)
    interview = result.get("interview")
    operations = interview.get("operations") if isinstance(interview, dict) else None
    for operation in operations if isinstance(operations, list) else ():
        if not isinstance(operation, dict) or operation.get("kind") != "set_runtime_definition":
            continue
        value = operation.get("value")
        tasks = value.get("human_tasks") if isinstance(value, dict) else None
        for task in tasks if isinstance(tasks, list) else ():
            if isinstance(task, dict):
                _task(task)
    return result


def _task(task: dict[str, Any]) -> None:
    assignment = task.get("assignment")
    if not isinstance(assignment, dict):
        return
    if assignment.get("user_ids") is None:
        assignment["user_ids"] = []
    if assignment.get("applicant") is False:
        del assignment["applicant"]
    applicant = assignment.get("applicant") is True
    scope = assignment.get("scope")
    role_scope = (
        isinstance(scope, dict)
        and isinstance(scope.get("role_ids"), list)
        and bool(scope.get("role_ids"))
    )
    if (
        assignment.get("mode") == "designated"
        and not applicant
        and assignment["user_ids"] == []
        and role_scope
    ):
        # A designation to a Role scope rather than one Human is a claimable pool.
        assignment["mode"] = "pool"
    if (
        assignment.get("mode") in ("multi_person", "any_one")
        and assignment["user_ids"] == []
        and role_scope
    ):
        # Several people were named as a mode, but the only declared selector is a Role.
        assignment["mode"] = "pool"
    mode = assignment.get("mode")
    actor = (
        "applicant"
        if applicant
        else "participant"
        if mode in ("multi_person", "any_one")
        else "assignee"
    )
    actions = task.get("actions")
    if actions is None or actions == []:
        default = "submit" if applicant else "complete"
        actions = task["actions"] = [{"action": default, "actor": actor, "outcome": default}]
    if not isinstance(actions, list):
        return
    for action in actions:
        if not isinstance(action, dict):
            continue
        name = action.get("action")
        if action.get("confirmation") is False:
            action["confirmation"] = True
        if name not in _COMPLETION:
            continue
        if not action.get("outcome"):
            action["outcome"] = name
        if mode == "pool" and action.get("actor") == "candidate":
            action["actor"] = "assignee"
        if applicant and action.get("actor") == "assignee":
            action["actor"] = "applicant"
    if (
        mode == "pool"
        and not any(isinstance(a, dict) and a.get("action") == "claim" for a in actions)
        and len(actions) < _ACTION_LIMIT
    ):
        actions.insert(0, {"action": "claim", "actor": "candidate"})
