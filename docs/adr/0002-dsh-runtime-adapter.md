---
status: accepted
---

# DSH behind a versioned gateway

V1 freezes official DSH `dsh-v0.1.6-alpha.2` at commit `ddefc45fbc7f8e46dd73185e68295696d1297887`, as validated by Spike 2. A separately packaged DSH Gateway satisfies the platform Business Capability interface and owns mapping, structured results, lifecycle events, timeouts, and cancellation; product modules never import DSH private/session/persistence types, DSH Core is not modified, and production packaging remains an entry gate before runtime integration.
