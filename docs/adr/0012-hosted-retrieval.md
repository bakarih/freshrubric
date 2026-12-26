# ADR-0012: Hosted retrieval, its contract, and the nightly refresh

- **Status:** Accepted
- **Date:** 2026-12-26
- **Deciders:** Bakari Holmes
- **Builds on:** [ADR-0004](0004-flex-consumption-hosting.md) (Flex Consumption), [ADR-0005e](0005-posting-model-and-test-policy.md#adr-0005e-a-retrieve-only-endpoint-alongside-the-generate-endpoint) (the retrieve-only endpoint), [ADR-0009](0009-search-index.md) (search), [ADR-0010](0010-spending-shutoff.md) (the shutoff).
- **Amends:** ADR-0005e, which hosted generation too, and [ADR-0009d](0009-search-index.md#adr-0009d-definitions-live-in-code-set-up-by-a-command), which gave the indexer no schedule.

## Context

SpectrumHire wants real postings in two tools: its Interview Plan Builder and its Interview Prep. freshrubric can already find postings, but only when someone types a command, and its postings are only as fresh as the last hand-run ingest.

ADR-0004 chose where to host, and ADR-0005e chose to offer a lookup without generation. What was left open: the exact request and answer, how a caller signs in, what's logged, how much can run at once, and what refreshes the postings.

What Microsoft's docs say, read on 2026-12-26:

- A function app on Flex Consumption can be limited to as few as one copy. The limit applies to each group of functions that scales on its own, not to the whole app.
- An app can hold several named access keys, and one can be replaced without touching the others.
- Only the *Search Service Contributor* role can run an indexer, and that role can also change or delete the index.

## Decision

### ADR-0012a: Azure Functions, asleep when unused

The lookup and the refresh run in one Function App on Flex Consumption, as ADR-0004 decided, using **`azure-functions`**, Microsoft's library and a new runtime dependency. It's added with the code that uses it.

- **No copy is kept awake.** Waking takes a few seconds, so there's a wake-up call to make first. Keeping one small copy awake would cost about $5 a month. That's the next step if lookups are often missed.
- **At most two copies** answer lookups at once, with 10 lookups each. Past 20 waiting, Azure turns new ones away. Both numbers are in `functions/host.json`.
- **Alternatives:** Azure Container Apps was slower to wake. Letting SpectrumHire read the search index directly would tie it to freshrubric's internals, and nothing would run the refresh. That stays the fallback.

### ADR-0012b: Retrieve only, with a written contract

The service answers one question: which real postings match this role? The contract is in [docs/contract/v1](../contract/v1/README.md), enforced by `src/freshrubric/contract.py`.

- **When nothing fits, the list is empty.** A posting that doesn't fit is worse than none.
- **The excerpt is word for word,** so a caller can check its own quotes, as ADR-0011c does here.
- **Generation isn't hosted.** It stays a command. SpectrumHire writes with its own prompts, and leaving generation out keeps the service from spending on a chat model.

### ADR-0012c: An access key per caller environment

Each environment that calls freshrubric gets its own named key, sent in the `x-functions-key` header. One can be replaced without breaking the other. Signing in through Microsoft Entra ID is stronger, but adds a request to every lookup and a secret that expires. The answers hold only public postings, so a leaked key exposes no private data, and the limits above and the shutoff cap what it could spend.

### ADR-0012d: As little as possible is sent, and roles aren't logged

- A request holds a role, a level and skill names. **Any other field is refused,** so a caller can't send a job post or a person's details by mistake.
- Logs hold the time taken, the number of postings and the kind of error. **They never hold a role or a skill.**
- A failed answer never repeats the request.
- **An unexpected error is logged by its type alone.** Its message or traceback could repeat a role, so nothing is left for Azure to log by itself.

### ADR-0012e: The service has its own sign-in

It signs in as itself, with a managed identity. It can search the index, and read and write the stored postings and its own files. Nothing else. The search service turns each lookup into a vector itself, with the key it already holds (ADR-0009e), so this service holds no Azure keys. It can't change the index.

### ADR-0012f: A nightly refresh, in two steps

1. **At 06:00 UTC a timer fetches every company in the seed list** and saves what changed. That's 1 AM Eastern in winter and 2 AM in summer.
2. **The indexer then runs on a daily schedule of its own,** later the same night. Running it from the service would need the role that can also delete the index.

If a company's board fails, its last good postings stay. From the second failed night in a row, each one sends an email, through the shutoff's email group (ADR-0010). `checkedAt` in an answer is when the boards were last checked, so a caller can tell when the refresh has stopped.

### ADR-0012g: Versions, and one shared set of examples

The version is in the address. New optional fields can be added to version 1. Renaming, removing or tightening a field needs `/v2/`, with both running for at least 30 days.

The example answers live in this repo. freshrubric's tests fail if its answers stop matching them, and a caller builds its stand-in for freshrubric from a fixed copy.

### ADR-0012h: A posting fits when its title says it's the same job

Search always returns its nearest matches, and the scores of a hybrid search are only ranks, so they can't say that nothing is close. Titles can.

- **The role's main words have to stand together in the posting's title,** in any order. *Manager, Engineering* fits *Engineering Manager*. *Product Marketing Manager* doesn't fit *Product Manager*.
- **They can go past a comma or a dash only if nothing else follows it there.** *Manager, Engineering* fits, but *Director, Product Design* isn't a product manager.
- **Level words don't count,** and a few words mean the same: *developer* and *engineer*, or *lead*, *head* and *manager*. An internship only fits a role that is one.
- **A slash offers a choice.** *AI/ML Engineer* fits both *AI Engineer* and *Machine Learning Engineer*.
- **Postings at the level that was asked for come first,** then those that name more of the skills.
- **The excerpt is one unbroken passage.** It's the one that names the most skills, and after that the one that starts where the posting describes the work.

**This prefers missing a posting to showing a wrong one.** *AI Platform Engineer* doesn't fit *AI Engineer*, for example. The alternatives were a cutoff on how close the vectors are, which needs tuning against the real index, and asking a model, which is slower and costs money on every lookup. 

### ADR-0012i: What it adds in Azure

| New | Why |
|---|---|
| A Flex Consumption plan with one Function App | Runs the lookup and the refresh |
| A second storage account | Holds the app's code package and access keys. The search service holds a key to the first account (ADR-0008b), and shouldn't be able to reach these. This account has no usable key at all |

- **Access keys are made by command, not in Bicep.** A template would either have to carry the value or could renew the key on a later deployment, which would lock callers out.
- **Code is published from the maintainer's machine** until M8, with an Entra sign-in. `infra/package.sh` builds the package from committed files and the locked library versions, and Azure installs those libraries itself.

## Consequences

- **New dependency:** `azure-functions`, when the service is built.
- **The first lookup after a quiet spell can be too slow** if nobody makes the wake-up call. A caller has to work without postings anyway.
- A posting published today shows up tomorrow. One that closed today can still be returned until the night's refresh.
- Both steps of the refresh have to work. If only the indexer fails, `checkedAt` still looks fresh, so the nightly check has to look at the index too.
- The hosted part of M9, the SpectrumHire integration, now comes before rubric and interview-prep generation here.

## Later notes

- **2026-12-26, the title rules on real titles:** 44 roles were tried against all 5,760 open postings at the 18 companies. Twelve jobs that none of them hires for, such as a nurse or a plumber, got nothing. Of the other 32, only *Financial Analyst* did. The first try let about 1 in 24 *Product Manager* matches through wrongly, which led to the rule about commas and dashes. `python -m freshrubric.evals.lookups` tries 25 roles on the real index.
