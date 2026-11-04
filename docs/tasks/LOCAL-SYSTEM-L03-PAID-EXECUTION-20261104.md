# L03 bounded real-provider acceptance

Approved by the Human on 2026-11-04: at most three calls, CNY 2.11 each / CNY 6.33 total.
All three approved calls have now completed; total recorded usage is CNY0.03. No further paid
dispatch is authorized by this batch. Ordinary implementation,
current-local loading, zero-fee reservation checks and browser read/write verification continue.

Use the existing work-order Agent and business in local TEST. Its new owned policy is
`cdf3fe11-c15c-4e8c-abbb-191ec4f6b0f9` r1, currently zero daily/monthly money. Parent policy, model
registry r10 and credential remain unchanged. After approval, append an explicitly selected policy
revision and a new version of the same Agent; preserve Web r5/H5 r6 and old conversations until
the new candidate is verified. No new Analyst round or external business operation.

Allow at most **three** real model dispatches, **CNY 2.11 per call / CNY 6.33 total**, including any
unknown outcome at its full reservation. The existing validated local tariff has input 200 and
output 800 hundredths per million tokens; the chosen 256-output profile reserves CNY 2.10 at the
documented full-context bound. Actual past short exchanges were about CNY 0.01, not a promise.
Recheck the current quote before dispatch; any larger quote stops this execution batch.

After the adapter and non-sending checks pass, the browser scenarios are:

1. “查看我已完成的设备报修工单。” — classify and read existing authorized instances.
2. “你好，今天心情不错，和我聊两句吧。” — ordinary dialogue, no claimed business execution.
3. “再帮我查看已完成的设备报修工单。” — drop the browser's result response once after dispatch;
   restore by reading the same retained request/turn, without another provider dispatch.

Record exact policy/model/Agent references, provider claim/receipt, actual usage, result and paid
dispatch count. Never replay an unknown provider outcome. Quota exhaustion, concurrency/rate tests
and lost-read recovery use zero-fee synthetic or pre-dispatch checks; they do not consume extra calls.
This allowance does not authorize unlimited Agent traffic, future knowledge processing charges,
PROD publication or external messages. If live execution is deferred, keep the new policy at zero
money and continue implementation with the pending real acceptance clearly recorded.

## Actual execution on 2026-11-04

All calls used owned policy r2 and Agent frozen r8
`eec77fc8-af15-437f-b531-e6cf076ab8ef`, with the retained LiteLLM adapter identity. Each reserved
CNY2.10 and completed at CNY0.01. The tariff was reread before dispatch. No automatic or manual
provider retry occurred.

| # | Exact input | Actual result | Input / output tokens |
| --- | --- | --- | --- |
| 1 | 查看我已完成的设备报修工单。 | Candidate query passed; four A-owned r26 work orders, all completed. | 594 / 49 |
| 2 | 你好，今天心情不错，和我聊两句吧。 | Published Web r8 ordinary conversation; `no_match`, no choices or Business effect. | 596 / 68 |
| 3 | 再帮我查看已完成的设备报修工单。 | A successful interaction GET response was deliberately lost. Browser showed recovery; reading the original turn restored its query choice, without a fourth model claim. | 596 / 50 |

The actual dialogue reply was: “你好呀！很高兴听到你今天心情不错～想聊点什么都可以，比如今天遇到的
有趣小事、想做的事，或者随便唠唠都行。我也可以帮你处理设备报修相关的事，需要的时候告诉我。”
It did not claim any operation had occurred.

Provider claims, respectively: `d7ddfb78-c9be-4c7b-8a83-76a507c84b35`,
`307f8cfd-eb1f-434a-a6f1-149b4ac68d9f`, `58f0a04a-df52-4a76-8784-cebc46a2155c`.
Normal conversation `5b9bd770-e48b-403b-859f-65f034c5bb06` retains dialogue turn
`32196802-c09b-4fdf-9300-18bb590535ee` and recovered query turn
`f8ec3648-c289-4add-95ea-28e4c8d80c58`. All three completions are `passed` / `real_provider`.
Current ledger count after recovery is exactly three for this policy; no existing claim was reset.


The third query then exposed a separate lost-result UI issue. The original invocation and receipt
were recovered after the page/read-path fix described in [L03](LOCAL-SYSTEM-L03-20261104.md).
Final ledger comparison still has exactly three passed claims, CNY0.03 total; recovery used only reads.
