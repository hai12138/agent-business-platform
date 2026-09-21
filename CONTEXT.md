# Agent业务产出平台

The platform publishes versioned Business Capabilities and coordinates their execution while keeping workflow, runtime, identity, and authorization technology behind platform-owned interfaces.

## Language

**Business Capability**:
A versioned platform contract that describes an invocable Query or Action independently of its runtime implementation.
_Avoid_: Tool, prompt, DSH session

**Platform User**:
The platform-owned durable identity used by business history and authorization.
_Avoid_: Keycloak user, OIDC subject

**Identity Binding**:
A mapping from provider, issuer, and subject to exactly one Platform User.
_Avoid_: Platform User ID

**Platform Role**:
A role limited to control-plane administration of the platform.
_Avoid_: Business Role, permission

**Business Role**:
A role used by platform authorization when deciding access to business resources and actions.
_Avoid_: Keycloak role, Platform Role

**Runtime Permission**:
An authorization decision made by the platform before dispatching a Business Capability.
_Avoid_: Prompt instruction

**Business Rule**:
A domain condition evaluated from authoritative platform state, separate from prompts and runtime configuration.
_Avoid_: Permission, prompt guardrail

**Service Identity**:
A non-human principal for machine execution that cannot satisfy a Human Task.
_Avoid_: Platform User

**Human Task**:
A workflow task that must be completed by an authorized Platform User, never a Service Identity.
_Avoid_: Automated action
