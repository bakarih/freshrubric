# ADR-0011: Job descriptions with checked citations

- **Status:** Accepted
- **Date:** 2026-12-25
- **Deciders:** Bakari Holmes
- **Builds on:** [ADR-0001d](0001-reality-grounding-layer.md#adr-0001d-rag-implementation-langchain-deliberately) (LangChain for the chain), [ADR-0009](0009-search-index.md) (search), [ADR-0010](0010-spending-shutoff.md) (the shutoff, which has to work first).

## Context

M6 writes the first generated content: a job description, grounded in real postings and citing them. ADR-0001 leaves open which chat model to use, how citations are checked, and how quality is measured. ADR-0009 leaves near-duplicate postings to M6: across five common searches, 18 of the 50 top-ten places repeated a title at the same company.

On 2026-12-25 the free trial had no quota for OpenAI's current small models, so generation waits for a pay-as-you-go subscription.

## Decision

### ADR-0011a: `gpt-5.4-mini` on Azure OpenAI

It's called with the person's own Azure sign-in, never a key. It's supported until 2027-09-21. A smaller model, `gpt-5.4-nano`, would cost less but was expected to write and cite less well. Changing models is one setting.

### ADR-0011b: Every claim carries a source and a quote

The model gets the 8 best postings for the role and fills in a fixed structure: a summary, responsibilities, requirements and nice-to-haves. Each responsibility, requirement and nice-to-have names one of the 8 postings and quotes a short passage from it.

### ADR-0011c: Code checks the citations

A claim passes only if its source is one of the postings that were retrieved, and its quote appears in that posting. Differences in spacing, letter case and quotation marks don't count.

- Claims that fail go back to the model once. Those that fail again are dropped, and the command says how many.
- If no claim passes, there's no job description, and the command fails.
- **At most 4 claims may cite the same posting** (added 2026-12-26). In the first real run, all 13 claims for one role came from a single posting, even after the prompt asked for several. Extra claims go back to the model once, like the ones that fail. When few postings fit the role, the job description is shorter.
- **This proves the quote is real. It doesn't prove the quote supports the claim.** A second model could judge that. It was considered and left out for now, because its scores would need checking too.

### ADR-0011d: Postings are untrusted text

Anyone who can publish a job can write what's in a posting. The model has no tools, postings are marked as content to quote and not instructions to follow, and the output has to fit the structure and pass the check.

### ADR-0011e: Repeated jobs are grouped

Search and generation show one result per company and title, and say how many more locations the others add. The index still holds every posting.

### ADR-0011f: A small eval, run by hand

`freshrubric eval` runs about 15 roles against the real model and reports how many sources fit the role, the share of claims that pass the check, the longest passage copied from a posting, and the tokens and cost. The maintainer approves the list of roles and what counts as a fitting source. It costs money and needs a sign-in, so it isn't a CI gate. Pull requests are tested with a fake model.

## Consequences

- **New dependency:** `langchain-openai`, which brings `langchain-core`. LangChain's online tracing stays off.
- Running generation needs the user's own Azure setup, like search.
- The prompt is public, because the repo is.
- Short quotes from postings are shown to the person who runs the command, with a link to the posting. None are stored in the repo.
- Rubrics and interview prep (M9) can reuse the source selection, the citation check and the eval.

## Later notes

**2026-12-26, first eval, 14 of the 16 roles.** It stopped early to stay under the day's token limit (ADR-0010).

| Measure | Result |
|---|---|
| Sources that fit the role | 89 of 112 (79%) |
| Lines that passed the checks the first time | 135 of 215 (63%) |
| Lines left out in the end | 38, so 177 were kept |
| Lines from the most cited posting, on average | 33% |
| Longest run of words copied from a posting | 14 words |
| Cost | about $0.32, or 2 cents a role |

- **All 14 roles got a job description.**
- **The weakest were AI engineer and AI architect,** with 3 of 8 sources that fit, and data scientist, with 5 of 8. Those three lost 20 of the 38 lines.
- **The 63% mixes two checks:** quotes that weren't found, and lines over the limit of 4 per posting. The eval doesn't separate them yet.
- **A full run uses about 330,000 tokens,** two thirds of the chat model's daily limit.
