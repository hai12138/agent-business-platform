# Same-Agent H5 execution review

Status: PASS_WITH_LIMITATIONS for the approved local execution on 2026-11-04. Parent: approved
[release-center A–D](CR-RELEASE-CENTER-COMPLETION-20261103.md). This is not a new Business or Agent.

## Prepared result (historical state before execution)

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


## Execution authorization

Human confirmed this exact H5 plan, including the A/B entry, two r6 test-resource additions and
one real model request within the stated ceiling. They also confirmed the three actual release UI
screenshots and reported no external test application; finish the local portion first. No further
permission is required for these exact operations. Original no-PROD/external-delivery, paused-suite
and retained-data boundaries remain.

## Executed result

Entry `66178756-3b32-4600-bbc0-732489dbd7c8` r1 was saved for exactly A/B and Web/H5.
Policy revision 39 appends r6 to only the two approved read/test resource lists. The other six
rules, both original rule IDs and the two existing members are preserved.

A submitted the exact approved H5 question once. Claim `1cf5c275-9f9f-4b4c-b96f-63987c6bf414`
passed as result `f895559e-e40f-4496-8c97-ab7bfcb68a9d`. It returned four A-owned r26 work orders,
all completed. The real provider completion records 599 input / 49 output tokens, CNY0.01, one
attempt; the verified ceiling was CNY2.11. Interim accepted/unknown readback became passed by
reading the original claim; no second submission or paid attempt occurred.

The administrator enabled the exact configuration from A's result. Candidate
`9d5605b4-e6e5-4397-b1aa-ad33e878980a` passed all 12 preflight checks as
`694b0f8b-0910-490d-89e9-b3bfad68e360`; deployment
`c2078d67-1029-4bf2-8f75-12884664dd87` is active r3 after a real pause/resume. H5 channel is
enabled r3 and bound to this deployment. Web remains on r5, with its prior deployment/channel
revisions unchanged.

H5 conversation `9d54af67-a6d2-4f0a-a984-e5f2d18a7bb5` returned the complete 116-byte published
knowledge r3 original and source for “报修单提交后由谁处理？请按知识库原文回答。” with zero
additional provider claims. During r6 pause, no H5 entry was offered, this conversation remained
readable and Web r5 remained available. After resume, A opened new H5 conversation
`b21e9830-ca36-4c80-9acb-99a439f05676`, still pinned to r6. C had no H5 entry and received 403
for A's known conversation. No new work order or business command was submitted.

Browser discovery exposed a portal read-queue timeout and a vertically squeezed 390px composer
hint. Both were fixed and retested on the same current-service path; see the acceptance record.
All 4,084 Web tests, typecheck, lint and build pass. Six historical fingerprints match, excluding
only the explicitly added r6 availability. Provider claim delta is one; RAGFlow/content-provider
completions remain three. No API restart, schema change or new permission was needed for the fixes.

Human approved the earlier three actual release screenshots, then explicitly confirmed
“人工视觉通过” on 2026-11-04 for `h5-r6-bound-desktop.png` and `h5-knowledge-fixed-390.png`.
The two new H5 visual items are closed. External apps are unavailable and the
Human directed completion of the local portion. PROD/external implementation, full backend and
independent suites, paused DSH and dependency gates remain outside this local completion claim.
