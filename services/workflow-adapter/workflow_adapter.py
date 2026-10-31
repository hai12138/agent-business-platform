"""Platform-owned REST boundary for the explicit Runtime worker; no provider-private types."""

from __future__ import annotations

import base64
import hashlib
import json
import re
from dataclasses import dataclass
from http.client import HTTPException
from typing import Any, Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import uuid4


@dataclass(frozen=True)
class EngineError:
    code: str
    outcome_unknown: bool = False


@dataclass(frozen=True)
class EngineRecord:
    id: str
    definition_id: str | None = None
    deployment_id: str | None = None
    instance_id: str | None = None
    name: str | None = None
    key: str | None = None
    version: int | None = None
    ended: bool | None = None
    business_key: str | None = None
    node_id: str | None = None
    command_id: str | None = None
    assignee: str | None = None
    owner: str | None = None
    delegation_state: str | None = None
    delete_reason: str | None = None
    activity_type: str | None = None
    task_id: str | None = None
    ended_at: str | None = None
    execution_id: str | None = None


@dataclass(frozen=True)
class EngineResult:
    trace_id: str
    engine_version: str | None = None
    error: EngineError | None = None
    records: tuple[EngineRecord, ...] = ()
    total: int | None = None


class WorkflowEnginePort(Protocol):
    def health(self, trace_id: str) -> EngineResult: ...
    def deploy(self, xml: str, trace_id: str) -> EngineResult: ...
    def deployment(self, deployment_id: str, trace_id: str) -> EngineResult: ...
    def definitions(self, deployment_id: str, trace_id: str) -> EngineResult: ...
    def start(self, definition_id: str, business_key: str, trace_id: str) -> EngineResult: ...
    def instance(
        self, instance_id: str, trace_id: str, *, history: bool = False
    ) -> EngineResult: ...
    def tasks(self, instance_id: str, trace_id: str, *, offset: int = 0) -> EngineResult: ...
    def complete(self, task_id: str, trace_id: str) -> EngineResult: ...
    def timers(self, instance_id: str, trace_id: str) -> EngineResult: ...
    def find_definitions(self, process_key: str, trace_id: str) -> EngineResult: ...
    def find_instances(
        self, definition_id: str, business_key: str, trace_id: str
    ) -> EngineResult: ...


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


class WorkflowEngineAdapter:
    """Explicit credentials, bounded HTTP, no redirects/proxies or provider exception leakage."""

    def __init__(
        self, base_url: str, username: str, password: str, *, timeout: float = 5.0
    ) -> None:
        url = urlsplit(base_url)
        if (
            url.scheme not in {"http", "https"}
            or not url.hostname
            or url.username
            or url.password
            or url.query
            or url.fragment
            or not 0 < timeout <= 60
        ):
            raise ValueError("Invalid workflow endpoint configuration")
        self._url = base_url.rstrip("/")
        self._authorization = "Basic " + base64.b64encode(
            (username + ":" + password).encode("utf-8")
        ).decode("ascii")
        self._timeout = timeout
        self._http = build_opener(ProxyHandler({}), _NoRedirect())

    def _request(
        self,
        method: str,
        path: str,
        trace_id: str,
        data: bytes | None = None,
        content_type: str = "application/json",
        *,
        allow_empty: bool = False,
    ) -> tuple[Any, EngineError | None]:
        uncertain = method != "GET"
        if not trace_id or len(trace_id) > 128 or any(ord(c) < 32 for c in trace_id):
            return None, EngineError("invalid_request")
        request = Request(
            self._url + path,
            data=data,
            method=method,
            headers={
                "Authorization": self._authorization,
                "Accept": "application/json",
                "X-Correlation-ID": trace_id,
                "Content-Type": content_type,
            },
        )
        try:
            with self._http.open(request, timeout=self._timeout) as response:
                if response.status == 204:
                    return {}, None
                raw = response.read(1048577)
                if not raw and allow_empty:
                    return {}, None
                if len(raw) > 1048576:
                    return None, EngineError("invalid_engine_response", uncertain)
                payload = json.loads(raw)
            if not isinstance(payload, dict):
                return None, EngineError("invalid_engine_response", uncertain)
            return payload, None
        except HTTPError as error:
            error.close()
            code = {
                400: "invalid_request",
                401: "engine_denied",
                403: "engine_denied",
                404: "not_found",
                409: "conflict",
                415: "invalid_request",
            }.get(error.code, "engine_http_error")
            return None, EngineError(code, uncertain and error.code >= 500)
        except TimeoutError:
            return None, EngineError("engine_timeout", uncertain)
        except URLError as error:
            code = (
                "engine_timeout" if isinstance(error.reason, TimeoutError) else "engine_unavailable"
            )
            return None, EngineError(code, uncertain)
        except (OSError, ValueError, HTTPException):
            return None, EngineError("invalid_engine_response", uncertain)

    def health(self, trace_id: str) -> EngineResult:
        body, error = self._request("GET", "/management/engine", trace_id)
        if error:
            return EngineResult(trace_id, error=error)
        if not isinstance(body.get("version"), str):
            return EngineResult(trace_id, error=EngineError("invalid_engine_response"))
        return EngineResult(trace_id, engine_version=body["version"])

    def _operation(
        self,
        method: str,
        path: str,
        trace_id: str,
        data: bytes | None = None,
        content_type: str = "application/json",
        *,
        collection: bool = False,
        history: bool = False,
        empty: bool = False,
    ) -> EngineResult:
        body, error = self._request(method, path, trace_id, data, content_type, allow_empty=empty)
        if error:
            return EngineResult(trace_id, error=error)
        try:
            rows = body["data"] if collection else ([] if empty else [body])
            if not isinstance(rows, list):
                raise ValueError("invalid collection")  # noqa: TRY004 -- preserve controlled invalid_engine_response mapping
            records = []
            for row in rows:
                if not isinstance(row, dict) or not isinstance(row.get("id"), str):
                    raise ValueError("invalid identity")  # noqa: TRY004 -- preserve controlled invalid_engine_response mapping
                mapped = {}
                for external, internal in (
                    ("processDefinitionId", "definition_id"),
                    ("deploymentId", "deployment_id"),
                    ("processInstanceId", "instance_id"),
                    ("name", "name"),
                    ("key", "key"),
                    ("businessKey", "business_key"),
                    ("taskDefinitionKey", "node_id"),
                    ("assignee", "assignee"),
                    ("owner", "owner"),
                    ("delegationState", "delegation_state"),
                    ("deleteReason", "delete_reason"),
                    ("activityType", "activity_type"),
                    ("taskId", "task_id"),
                    ("endTime", "ended_at"),
                    ("executionId", "execution_id"),
                ):
                    value = row.get(external)
                    if value is not None and not isinstance(value, str):
                        raise ValueError("invalid field")
                    mapped[internal] = value
                activity_id = row.get("activityId")
                if activity_id is not None:
                    if not isinstance(activity_id, str) or (
                        mapped["node_id"] is not None and mapped["node_id"] != activity_id
                    ):
                        raise ValueError("invalid activity identity")
                    mapped["node_id"] = activity_id
                description = row.get("description")
                if isinstance(description, str) and description.startswith("platform-command:"):
                    mapped["command_id"] = description.removeprefix("platform-command:")
                # Older REST shapes expose association links. Extract IDs, never follow URLs.
                for external, internal, segment in (
                    (
                        "processDefinitionUrl",
                        "definition_id",
                        "/repository/process-definitions/",
                    ),
                    (
                        "processInstanceUrl",
                        "instance_id",
                        "/runtime/process-instances/",
                    ),
                ):
                    link = row.get(external)
                    if mapped[internal] is None and link is not None:
                        if not isinstance(link, str):
                            raise ValueError("invalid association")
                        path = urlsplit(link).path
                        if segment not in path:
                            raise ValueError("invalid association")
                        identifier = path.split(segment, 1)[1]
                        if not identifier or "/" in identifier:
                            raise ValueError("invalid association")
                        mapped[internal] = unquote(identifier)
                version = row.get("version")
                if version is not None and type(version) is not int:
                    raise ValueError("invalid version")
                ended = row.get("ended")
                if history:
                    ended = row.get("endTime") is not None
                if ended is not None and type(ended) is not bool:
                    raise ValueError("invalid lifecycle")
                records.append(EngineRecord(row["id"], **mapped, version=version, ended=ended))
            total = body.get("total") if collection else None
            if total is not None and (type(total) is not int or total < len(records)):
                raise ValueError("invalid collection total")
            return EngineResult(trace_id, records=tuple(records), total=total)
        except (KeyError, TypeError, ValueError):
            return EngineResult(
                trace_id, error=EngineError("invalid_engine_response", method != "GET")
            )

    def deploy(self, xml: str, trace_id: str) -> EngineResult:
        boundary = "workflow-" + uuid4().hex
        data = (
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
            'filename="gate.bpmn20.xml"\r\nContent-Type: application/xml\r\n\r\n'
            + xml
            + f"\r\n--{boundary}--\r\n"
        ).encode("utf-8")
        return self._operation(
            "POST",
            "/repository/deployments",
            trace_id,
            data,
            "multipart/form-data; boundary=" + boundary,
        )

    def deployment(self, deployment_id: str, trace_id: str) -> EngineResult:
        return self._operation(
            "GET", "/repository/deployments/" + quote(deployment_id, safe=""), trace_id
        )

    def definitions(self, deployment_id: str, trace_id: str) -> EngineResult:
        return self._operation(
            "GET",
            "/repository/process-definitions?"
            + urlencode({"deploymentId": deployment_id, "size": 100, "start": 0}),
            trace_id,
            collection=True,
        )

    def start(self, definition_id: str, business_key: str, trace_id: str) -> EngineResult:
        return self._operation(
            "POST",
            "/runtime/process-instances",
            trace_id,
            json.dumps(
                {"processDefinitionId": definition_id, "businessKey": business_key}
            ).encode(),
        )

    def instance(self, instance_id: str, trace_id: str, *, history: bool = False) -> EngineResult:
        prefix = (
            "/history/historic-process-instances/" if history else "/runtime/process-instances/"
        )
        return self._operation(
            "GET", prefix + quote(instance_id, safe=""), trace_id, history=history
        )

    def tasks(self, instance_id: str, trace_id: str, *, offset: int = 0) -> EngineResult:
        if type(offset) is not int or offset < 0:
            return EngineResult(trace_id, error=EngineError("invalid_request"))
        return self._operation(
            "GET",
            "/runtime/tasks?"
            + urlencode({"processInstanceId": instance_id, "size": 100, "start": offset}),
            trace_id,
            collection=True,
        )

    def complete(self, task_id: str, trace_id: str) -> EngineResult:
        return self._operation(
            "POST",
            "/runtime/tasks/" + quote(task_id, safe=""),
            trace_id,
            b'{"action":"complete"}',
            empty=True,
        )

    def read_task(self, task_id: str, trace_id: str, *, history: bool = False) -> EngineResult:
        prefix = "/history/historic-task-instances/" if history else "/runtime/tasks/"
        return self._operation("GET", prefix + quote(task_id, safe=""), trace_id, history=history)

    def claim_task(self, task_id: str, assignee: str, trace_id: str) -> EngineResult:
        return self._operation(
            "POST",
            "/runtime/tasks/" + quote(task_id, safe=""),
            trace_id,
            json.dumps({"action": "claim", "assignee": assignee}).encode(),
            empty=True,
        )

    def release_task(self, task_id: str, command_id: str, trace_id: str) -> EngineResult:
        return self._assignment(task_id, None, None, None, command_id, trace_id)

    def assign_task(
        self, task_id: str, assignee: str, command_id: str, trace_id: str
    ) -> EngineResult:
        return self._assignment(task_id, assignee, None, None, command_id, trace_id)

    def delegate_task(
        self, task_id: str, owner: str, delegate: str, command_id: str, trace_id: str
    ) -> EngineResult:
        return self._assignment(task_id, delegate, owner, "pending", command_id, trace_id)

    def _assignment(
        self,
        task_id: str,
        assignee: str | None,
        owner: str | None,
        delegation: str | None,
        command_id: str,
        trace_id: str,
    ) -> EngineResult:
        return self._operation(
            "PUT",
            "/runtime/tasks/" + quote(task_id, safe=""),
            trace_id,
            json.dumps(
                {
                    "assignee": assignee,
                    "owner": owner,
                    "delegationState": delegation,
                    "description": "platform-command:" + command_id,
                }
            ).encode(),
            empty=True,
        )

    def resolve_task(self, task_id: str, trace_id: str) -> EngineResult:
        return self._operation(
            "POST",
            "/runtime/tasks/" + quote(task_id, safe=""),
            trace_id,
            b'{"action":"resolve"}',
            empty=True,
        )

    def cancel_instance(self, instance_id: str, command_id: str, trace_id: str) -> EngineResult:
        return self._operation(
            "DELETE",
            "/runtime/process-instances/"
            + quote(instance_id, safe="")
            + "?"
            + urlencode({"deleteReason": "platform-command:" + command_id}),
            trace_id,
            empty=True,
        )

    def complete_task(
        self, task_id: str, outcome: str, marker: str, command_id: str, trace_id: str
    ) -> EngineResult:
        return self._operation(
            "POST",
            "/runtime/tasks/" + quote(task_id, safe=""),
            trace_id,
            json.dumps(
                {
                    "action": "complete",
                    "variables": [
                        {
                            "name": "platform_outcome",
                            "type": "string",
                            "value": outcome,
                        },
                        {
                            "name": "platform_route",
                            "type": "string",
                            "value": hashlib.sha256(outcome.encode()).hexdigest(),
                        },
                        {"name": marker, "type": "string", "value": command_id},
                    ],
                }
            ).encode(),
            empty=True,
        )

    def completion_marker(self, instance_id: str, marker: str, trace_id: str) -> EngineResult:
        body, error = self._request(
            "GET",
            "/history/historic-variable-instances?"
            + urlencode(
                {
                    "processInstanceId": instance_id,
                    "variableName": marker,
                    "excludeTaskVariables": "true",
                    "size": 2,
                    "start": 0,
                }
            ),
            trace_id,
        )
        if error:
            return EngineResult(trace_id, error=error)
        try:
            rows = body["data"]
            if type(body.get("total")) is not int or body["total"] != 1 or len(rows) != 1:
                return EngineResult(trace_id)
            row, variable = rows[0], rows[0]["variable"]
            if (
                row["processInstanceId"] != instance_id
                or variable["name"] != marker
                or not isinstance(variable["value"], str)
            ):
                raise ValueError("invalid marker")
            return EngineResult(
                trace_id,
                records=(
                    EngineRecord(
                        str(row["id"]),
                        instance_id=instance_id,
                        name=marker,
                        command_id=variable["value"],
                    ),
                ),
            )
        except (KeyError, IndexError, TypeError, ValueError):
            return EngineResult(trace_id, error=EngineError("invalid_engine_response"))

    def timers(self, instance_id: str, trace_id: str) -> EngineResult:
        return self._operation(
            "GET",
            "/management/timer-jobs?"
            + urlencode({"processInstanceId": instance_id, "size": 100, "start": 0}),
            trace_id,
            collection=True,
        )

    def finished_activities(
        self, instance_id: str, trace_id: str, *, offset: int = 0
    ) -> EngineResult:
        return self._operation(
            "GET",
            "/history/historic-activity-instances?"
            + urlencode(
                {
                    "processInstanceId": instance_id,
                    "finished": "true",
                    "size": 100,
                    "start": offset,
                    "sort": "endTime",
                    "order": "asc",
                }
            ),
            trace_id,
            collection=True,
            history=True,
        )

    def waiting_activities(
        self, instance_id: str, trace_id: str, *, offset: int = 0
    ) -> EngineResult:
        if type(offset) is not int or offset < 0:
            return EngineResult(trace_id, error=EngineError("invalid_request"))
        return self._operation(
            "GET",
            "/history/historic-activity-instances?"
            + urlencode(
                {
                    "processInstanceId": instance_id,
                    "finished": "false",
                    "activityType": "receiveTask",
                    "size": 100,
                    "start": offset,
                }
            ),
            trace_id,
            collection=True,
            history=True,
        )

    def execution(self, execution_id: str, trace_id: str) -> EngineResult:
        return self._operation(
            "GET", "/runtime/executions/" + quote(execution_id, safe=""), trace_id
        )

    def resume_execution(
        self, execution_id: str, marker: str, command_id: str, trace_id: str
    ) -> EngineResult:
        if (
            re.fullmatch(r"platform_capability_[a-z0-9_]{1,128}", marker) is None
            or not command_id
            or len(command_id) > 160
            or any(ord(c) < 32 for c in command_id)
        ):
            return EngineResult(trace_id, error=EngineError("invalid_request"))
        return self._operation(
            "PUT",
            "/runtime/executions/" + quote(execution_id, safe=""),
            trace_id,
            json.dumps(
                {
                    "action": "signal",
                    "variables": [
                        {"name": marker, "type": "string", "value": command_id},
                    ],
                }
            ).encode(),
            empty=True,
        )

    def deadletter_timers(
        self, instance_id: str, trace_id: str, *, offset: int = 0
    ) -> EngineResult:
        return self._operation(
            "GET",
            "/management/deadletter-jobs?"
            + urlencode(
                {
                    "processInstanceId": instance_id,
                    "timersOnly": "true",
                    "size": 100,
                    "start": offset,
                }
            ),
            trace_id,
            collection=True,
        )

    def find_definitions(self, process_key: str, trace_id: str) -> EngineResult:
        return self._operation(
            "GET",
            "/repository/process-definitions?"
            + urlencode({"key": process_key, "size": 2, "start": 0}),
            trace_id,
            collection=True,
        )

    def find_instances(self, definition_id: str, business_key: str, trace_id: str) -> EngineResult:
        return self._operation(
            "GET",
            "/history/historic-process-instances?"
            + urlencode(
                {
                    "processDefinitionId": definition_id,
                    "businessKey": business_key,
                    "size": 2,
                    "start": 0,
                }
            ),
            trace_id,
            collection=True,
            history=True,
        )
