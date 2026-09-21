---
status: accepted
---

# Flowable workflow engine behind a platform Adapter

V1 uses Flowable `8.0.0` and bpmn-js `18.28.0`, validated by Spike 1 at commit `8d1c5f6945bfb4e3da2ff2a097e31bb911a2f1bc`. The browser and product modules depend only on a platform-owned `WorkflowEngineAdapter`; Flowable public interfaces sit behind that seam, Flowable owns its schema and `ACT_*` tables, and the bpmn.io watermark remains visible. Every pin change must rerun the Spike contract matrix plus PostgreSQL, REST, recovery, and operations gates.
