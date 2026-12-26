# ADR-0010: The spending shutoff

- **Status:** Accepted
- **Date:** 2026-12-25
- **Deciders:** Bakari Holmes
- **Builds on:** [ADR-0001g](0001-reality-grounding-layer.md#adr-0001g-cost-ceiling-and-kill-switch) (a real cost ceiling has to be built), [ADR-0009a](0009-search-index.md#adr-0009a-hybrid-search-now-while-the-trial-limits-spending) (the shutoff has to work before the subscription becomes pay-as-you-go).
- **Amends:** how ADR-0001g and [ADR-0008d](0008-azure-foundation.md#adr-0008d-cost-limits) trigger the shutoff, and what it does to the models.

## Context

Generation needs a chat model, and a free trial has no quota for OpenAI's current small ones. Upgrading to pay-as-you-go removes the trial's spending limit for good. From then on, nothing but freshrubric's own shutoff would stop a runaway bill.

ADR-0001g planned a chain from the monthly budget to an automation that sets the models' quota to 0. What Microsoft's docs and the subscription itself showed on 2026-12-25:

- **Budgets react slowly.** Cost data arrives 8 to 24 hours late, and budgets are checked once a day.
- **Token counts are available per model deployment** as an Azure Monitor metric. The first index build used 1.7 million.
- **The docs don't say whether a quota can be 0.** A deployment can be paused instead, through a stable API version. It stops serving requests and keeps its settings.
- **Azure has its own cost controls for AI models,** which block requests over a token or dollar budget. They're in preview, let requests through when a check is slow, and don't say whether embeddings are covered.

## Decision

### ADR-0010a: A daily token limit is the main trigger

An alert adds up each model's tokens over the last 24 hours and checks them every 5 minutes. Going over the limit starts the shutoff.

| Limit | Embeddings | Chat model |
|---|---|---|
| Tokens a minute | 200,000 | 50,000 |
| Tokens a day | 3 million | 500,000 |

The per-minute limits cap how much can be spent before the alert reacts. Every new model deployment gets both limits.

**The $20 budget is the backup.** At 100% it starts the same shutoff. It catches slow spending that stays under the daily limits.

### ADR-0010b: The shutoff pauses every model

An alert group emails the maintainer and starts a small workflow (an Azure Logic App on the pay-per-use plan). The workflow lists the account's model deployments and pauses each one. Pausing embeddings also stops search, which is accepted.

- **The models stay paused until someone resumes them.** Nothing resumes them on a timer.
- **Resuming too early doesn't stick.** The alert keeps firing while the last 24 hours are over the limit, so the models are paused again.
- **A deployment from Bicep resumes them,** because the template says they should be running. The same alert applies.

### ADR-0010c: Narrow permissions

The workflow has its own identity, with a custom role that can only read and change model deployments, on this one account. Azure's built-in roles that allow this also allow calling the models.

The workflow's trigger address works like a password, so it's never an output and is never printed.

### ADR-0010d: Proven on real Azure before the upgrade

The shutoff is triggered for real with a very low limit, and the time it takes is recorded here. It's triggered again whenever a model is added, before that model is used for anything else.

## Alternatives

- **The budget alone** is simpler, but could react a day or two late.
- **Azure's own cost controls** would be less to build. They can be reconsidered when they're out of preview.

## Consequences

- New Azure resource types: a Logic App, an alert group, metric alerts and a custom role. At this scale they should cost about nothing.
- **It isn't instant.** Spending continues until the alert fires and the workflow finishes. The per-minute limits keep that small.
- **It only covers Azure OpenAI.** Everything else is on free or near-free tiers, by design.
- The budget path can only be tested with a test message, because real spending can't be faked.
- Raising a daily limit is a template change, with a preview and the maintainer's yes (ADR-0008e).

## Later notes

**2026-12-26 (UTC), first live tests** on the embeddings model, with the daily limit lowered for the test:

- **Triggered for real:** the model was paused 3 min 43 s after the searches that crossed the limit began. Searches were then refused with HTTP 423.
- **Resumed too early:** the model was paused again about 9 minutes later.
- **The repeating alert also repeated its email.** Azure sends one every 5 to 10 minutes while the limit is exceeded. Each limit now has two alerts: one repeats the pause, and one emails once. In the test, two pauses 10 minutes apart came with one email alert.
- **The budget path is still untested.** Azure refuses test messages on a free trial ("Free subscription not supported"), so that waits for the upgrade. The budget starts the same alert group as the token alert, which worked every time.

**2026-12-26 (UTC), the chat model:** the limit was set to 1,000 tokens for the test, and one call used 2,025.

- **The workflow paused both models 5 min 16 s after the call.** Embeddings were refused right away, but the chat model kept answering.
- **The pause spreads slowly for this model.** Azure said "Paused" at once, but the first refusals came about 5 minutes later. After 11 minutes about 1 call in 5 still got through, and it took 18 minutes until every call was refused. Microsoft's docs don't mention the delay.
- **What that can cost:** about 23 minutes at the per-minute limit, or about $6 if every token were output. The limit applies whether the model is paused or not.
- **Azure's "Paused" isn't proof.** To check a shutoff, call the model.
- **The budget path works.** After the upgrade, Azure accepted a budget test message, and both models were marked paused within 7 seconds.
- **Resuming is slow too:** about 14 minutes until every chat call worked. A few refusals can still turn up after that.
