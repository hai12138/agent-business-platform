# Agent业务产出平台

The platform publishes versioned Business Capabilities and coordinates their execution while keeping workflow, runtime, identity, and authorization technology behind platform-owned interfaces.

## Language

**Business Capability**:
A versioned platform contract that describes an invocable Query or Action independently of its runtime implementation.
_Avoid_: Tool, prompt, DSH session

**Platform User**:
The platform-owned durable identity for a Human User, used by business history and authorization independently of any login provider.
_Avoid_: Keycloak user, OIDC subject

**Human User**:
A person represented inside the platform by a Platform User. Human Users and Service Identities are disjoint principal kinds.
_Avoid_: Service Identity, Keycloak user

**Identity Provider**:
An external authority identified by an exact issuer that authenticates identities without owning Platform User IDs.
_Avoid_: Platform User store, Keycloak private database

**Identity Binding**:
A mapping from provider, issuer, and subject to exactly one Platform User.
_Avoid_: Platform User ID

**Organization**:
A platform-owned enterprise identity that contains an Organization Unit hierarchy and remains stable independently of external directory records.
_Avoid_: Keycloak Group, external tenant ID

**Organization Unit**:
A node inside one Organization hierarchy, representing a structural place to which Platform Users may belong.
_Avoid_: Keycloak Group, Business Role

**Organization Membership**:
The dated association of one Platform User with one Organization Unit. A Platform User may hold several memberships.
_Avoid_: Permission, role assignment

**Primary Membership**:
The single active Organization Membership designated as a Platform User's default organizational placement.
_Avoid_: Exclusive membership

**External Organization Binding**:
A source-qualified mapping from an external organization record to a platform-owned Organization or Organization Unit.
_Avoid_: Platform organization ID, authoritative organization record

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
A platform-owned non-human principal for machine execution that cannot be treated as a Platform User or satisfy a Human Task.
_Avoid_: Platform User

**Human Task**:
A workflow task that must be completed by an authorized Platform User, never a Service Identity.
_Avoid_: Automated action
