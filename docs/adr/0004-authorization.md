---
status: accepted
---

# Platform-owned authorization behind PyCasbin

V1 uses PyCasbin `1.43.0` behind a platform-owned authorization interface. Platform Roles, Business Roles, Runtime Permissions, contextual Business Rules, data scope, Human Users, and Service Identities stay distinct; unknown states deny, current platform state governs the next request, and neither permissions nor Business Rules may be encoded in prompts.
