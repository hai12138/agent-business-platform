# Same-Agent H5 execution review

Status: concrete execution review pending. Parent: approved
[release-center A–D](CR-RELEASE-CENTER-COMPLETION-20261103.md). This is not a new Business or Agent.

## Prepared result

The browser saved and froze r6 of Agent `14f13701-c336-4728-a5a6-ced0bbbd9d1d`:
`e8a8de34-9ca4-4a95-925a-cd37d1290321`, integrity hash
`ae57fc280c59fc6e86ecd50aeda585c98ae1616fa5153fad2851efa793397c6a`.
Read-only comparison confirms the only configuration change from r5 is
`channel_intent: [web] → [web,h5]`; all seven r26 capabilities, knowledge r3, model policy,
interaction and other configuration fields match. Existing Web deployment remains on r5.
No runtime configuration, test claim, availability or release deployment exists for r6 yet.

The current browser form is prepared but not saved: access users and TEST audience are exactly
A `ffb985cb-3410-42f6-bfed-8442a9bd2cce` and B `0a1c67b3-8cdd-4b41-bede-8d9f730dff81`,
channels Web/H5. Denied C and the administrator are not added to the audience.

## Exact execution decision

1. Save that r6 entry policy through the existing page.
2. In existing role `b298c0af-0147-45c0-ace3-bb349e6f06b7` (设备报修验收来源读取), append only r6
   to the existing TEST/explicit_resources agent_test_runtime/read and test resource lists.
   Preserve r4/r5 IDs, both rule IDs, the other six policy rows and the existing A/B members.
   Current policy revision is 38; reread before save and preserve any newer unrelated work.
   No deploy, release, model or Business permission is granted to A/B; C remains unchanged.
3. A submits exactly one H5 candidate Query: “请查询我的设备报修工单，告诉我当前处理状态。”
   Use the existing real DeepSeek Agent-intent path, one provider attempt and no automatic retry.
   Existing admission reserves up to 211 minor CNY units (CNY2.11) for this bounded request;
   the comparable prior successful query recorded one minor unit (CNY0.01). The latter is historical
   usage, not a guaranteed price. Stop before dispatch if the resolved cap exceeds CNY2.11.
   No RAGFlow query/document, Analyst message, extra paid conversation or budget reset is included.
4. On a matching passing H5 result, M enables the exact r6 configuration, prepares/preflights/promotes
   the same immutable r6 through Release Center and binds only the existing H5 channel
   `9bd3bd67-d35a-46f9-8152-ed91836db41c`. Leave Web on r5 for side-by-side channel verification.
5. A opens H5, creates an ordinary conversation, reads published original knowledge locally without
   provider execution, and verifies new admission/old-conversation behavior. C remains denied.
   Verify actual retained hashes/receipts, no duplicate effect and zero extra provider claims.

If the single real request fails or is unknown, retain its original key/receipt and inspect it;
this decision does not authorize a second paid attempt. No schema installation, PROD or external
message delivery is part of this execution.

## Why a decision is required

The parent D section reserves actual account grants for a concrete review and explicitly says
paid calls are not authorized by A–D. The earlier real Agent-intent operator approval remains in
place, but does not remove this later task-specific execution boundary. The entry and rule drafts
are now exact and reviewable. Ordinary code work, current-service synchronization and approved
release operations do not need another authorization.
