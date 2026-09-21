---
status: accepted
---

# Business Capability is the runtime seam

A Business Capability is a versioned Query or Action contract carrying a capability ID/version, opaque principal/context references, structured input, and an idempotency key for Actions. Authorization occurs before dispatch, runtime output is normalized into a versioned structured result, and prompts cannot carry permissions or Business Rules; this keeps product modules independent of DSH and preserves the option for multiple runtime adapters only when a real variation exists.
